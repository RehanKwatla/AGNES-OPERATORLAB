import json
from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError

from app.ai.candidate_generator import generate_candidates
from app.ai.response_parser import normalize_and_hash_source, validate_candidate_ast
from app.ai.schemas import CandidateGenerationRequest
from app.config import get_settings
from app.models.candidate import CandidateEvaluation
from app.services.candidates import _eval_to_response, rank_batch_evaluations

BASELINE = "def sparse_gemm(A, B):\n    return A @ B\n"


def test_schema_validation_enforces_locked_constraints():
    req = CandidateGenerationRequest(source_code=BASELINE)
    assert req.top_p == 0.9
    assert req.temperature == 0.7
    assert req.max_tokens == 4096
    assert req.num_candidates == 5

    with pytest.raises(ValidationError):
        CandidateGenerationRequest(source_code="   ")
    with pytest.raises(ValidationError):
        CandidateGenerationRequest(source_code=BASELINE, top_p=0.0)
    with pytest.raises(ValidationError):
        CandidateGenerationRequest(source_code=BASELINE, num_candidates=3)  # type: ignore[arg-type]


def test_ast_validation_and_deduplication():
    ok = validate_candidate_ast("def sparse_gemm(A, B):\n    return A.dot(B)\n")
    assert ok.valid is True
    assert ok.status == "valid"

    bad_syn = validate_candidate_ast("def sparse_gemm(A, B)\n    return A @ B\n")
    assert bad_syn.valid is False
    assert bad_syn.status == "invalid_syntax"

    bad_sig = validate_candidate_ast("def dense_gemm(A, B):\n    return A @ B\n")
    assert bad_sig.valid is False
    assert bad_sig.status == "invalid_signature"

    bad_arity = validate_candidate_ast("def sparse_gemm(A):\n    return A\n")
    assert bad_arity.valid is False
    assert bad_arity.status == "invalid_signature"

    _, norm1 = normalize_and_hash_source("def sparse_gemm(A, B):\n    return A @ B\n")
    _, norm2 = normalize_and_hash_source("def sparse_gemm(A, B):\n    # comment ignored in AST\n    return A @ B\n")
    assert norm1 == norm2


def test_generate_five_candidates_with_duplicates_and_invalid(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "server-key")

    contents = [
        json.dumps({"source": "def sparse_gemm(A, B):\n    return A @ B\n", "strategy": "matmul"}),
        json.dumps({"source": "def sparse_gemm(A, B):\n    # same AST\n    return A @ B\n", "strategy": "dup"}),
        json.dumps({"source": "def sparse_gemm(A, B):\n    return A.dot(B)\n", "strategy": "dot"}),
        json.dumps({"source": "def wrong_name(A, B):\n    return A @ B\n", "strategy": "bad sig"}),
        "not-valid-json",
    ]

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "resp-batch",
                "model": "agnes-2.5-flash",
                "choices": [{"index": i, "message": {"content": c}} for i, c in enumerate(contents)],
                "usage": {"prompt_tokens": 30, "completion_tokens": 80},
            },
        )

    req = CandidateGenerationRequest(source_code=BASELINE, instructions="Vectorize CSR product")
    result = generate_candidates(req, rows=32, cols=32, inner_dim=32, density=0.2, transport=httpx.MockTransport(handler))
    batch = result.batch
    assert batch.requested_candidates == 5
    assert batch.generated_candidates == 4
    assert batch.failed_candidates == 1
    assert batch.unique_candidates == 2
    assert batch.generation_status == "partial"

    c0, c1, c2, c3, c4 = batch.candidates
    assert c0.validation_status == "valid" and not c0.is_duplicate
    assert c1.is_duplicate is True and c1.duplicate_of_candidate_id == c0.candidate_id
    assert c2.validation_status == "valid" and not c2.is_duplicate
    assert c3.validation_status == "invalid_signature"
    assert c4.generation_status == "failed" and c4.validation_status == "malformed"
    assert len(c0.content_sha256) == 64


def test_provider_usage_missing_is_explicit_and_not_zero(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "mock-key")

    def handler(_request: httpx.Request) -> httpx.Response:
        choices = [
            {"index": index, "message": {"content": json.dumps({"source": f"def sparse_gemm(A, B):\n    v={index}\n    return A @ B\n"})}}
            for index in range(5)
        ]
        return httpx.Response(200, json={"id": "no-usage", "model": settings.agnes_model, "choices": choices})

    result = generate_candidates(
        CandidateGenerationRequest(source_code=BASELINE),
        rows=8,
        cols=8,
        inner_dim=8,
        density=0.2,
        transport=httpx.MockTransport(handler),
    )
    assert len(result.provider_usage) == 1
    usage = result.provider_usage[0]
    assert usage.response_id == "no-usage"
    assert usage.usage_status == "usage_unavailable"
    assert usage.input_tokens is None
    assert usage.output_tokens is None
    assert all(candidate.prompt_tokens is None and candidate.completion_tokens is None for candidate in result.batch.candidates)


@pytest.mark.parametrize("failure_stage", ["candidate_persistence", "candidate_evaluation"])
def test_provider_usage_is_durable_before_later_pipeline_failure(monkeypatch, failure_stage):
    from types import SimpleNamespace

    from app.models import ProviderRequestUsage
    from app.services.candidates import run_candidate_batch_pipeline

    candidate_id = uuid4()
    candidate = SimpleNamespace(
        candidate_id=str(candidate_id), source_code=BASELINE, content_sha256="a" * 64,
        normalized_sha256="b" * 64, is_duplicate=False, duplicate_of_candidate_id=None,
        generation_status="succeeded", validation_status="valid", validation_error=None,
        model="mock-model", response_id="response-1", prompt_tokens=None,
        completion_tokens=None, temperature=0.7, top_p=0.9, max_tokens=4096,
        strategy_note=None, error_code=None, error_message=None,
    )
    gen_batch = SimpleNamespace(
        candidates=[candidate], generated_candidates=1, unique_candidates=1,
        failed_candidates=0, fallback_used=False, fallback_reason=None,
        generation_status="succeeded",
    )
    usage = SimpleNamespace(
        request_index=0, provider_name="provider.test", model_name="mock-model",
        response_id="response-1", candidate_ids=[str(candidate_id)],
        request_status="succeeded", usage_status="reported", input_tokens=12,
        output_tokens=8, total_tokens=20, cached_tokens=None, retry_count=0, error_code=None,
    )
    monkeypatch.setattr(
        "app.services.candidates.generate_candidates",
        lambda *args, **kwargs: SimpleNamespace(batch=gen_batch, provider_usage=[usage]),
    )
    monkeypatch.setattr("app.services.candidates.latest_source", lambda *args: None)

    class Session:
        def __init__(self):
            self.pending = []
            self.committed = []

        def get(self, model, _id):
            return SimpleNamespace(
                id=_id, rows=8, cols=8, inner_dim=8, density=0.25, dtype="float64", seed=1, atol=1e-6,
            )

        def add(self, item):
            self.pending.append(item)

        def commit(self):
            self.committed.extend(self.pending)
            self.pending.clear()

        def flush(self):
            if failure_stage == "candidate_persistence":
                raise RuntimeError("simulated candidate artifact persistence failure")

    db = Session()
    batch = SimpleNamespace(
        id=uuid4(), experiment_id=uuid4(), sampling_configuration={"source_code": BASELINE},
        function_name="sparse_gemm", operator_code="sparse-gemm", instructions="",
        status="queued",
    )
    if failure_stage == "candidate_evaluation":
        monkeypatch.setattr(
            "app.engine.runner.run_operator",
            lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("simulated evaluator failure")),
        )

    with pytest.raises(RuntimeError):
        run_candidate_batch_pipeline(db, batch)

    durable_usage = [item for item in db.committed if isinstance(item, ProviderRequestUsage)]
    assert len(durable_usage) == 1
    assert durable_usage[0].batch_id == batch.id
    assert durable_usage[0].response_id == "response-1"
    assert durable_usage[0].input_tokens == 12
    assert durable_usage[0].candidate_ids == [str(candidate_id)]


def test_correctness_first_ranking_rejects_faster_incorrect_and_unverified():
    batch_id = uuid4()
    trusted_cases = [{
        "measurement_method": "host_wall_process",
        "measurement_verified": True,
        "measurement_status": "MEASUREMENT_VERIFIED",
        "reference_measurement_record_sha256": "e" * 64,
        "baseline_measurement_record_sha256": "a" * 64,
        "candidate_measurement_record_sha256": "b" * 64,
    }]
    c_fast_wrong = CandidateEvaluation(
        candidate_id=uuid4(),
        batch_id=batch_id,
        execution_status="succeeded",
        verification_status="fail",
        max_abs_error=0.5,
        candidate_median_seconds=0.0001,
        speedup=50.0,
        cases=trusted_cases,
    )
    c_timeout = CandidateEvaluation(
        candidate_id=uuid4(),
        batch_id=batch_id,
        execution_status="failed",
        verification_status="error",
        rejection_reason="Timed out",
        candidate_median_seconds=None,
    )
    c_pass_slower = CandidateEvaluation(
        candidate_id=uuid4(),
        batch_id=batch_id,
        execution_status="succeeded",
        verification_status="pass",
        max_abs_error=1e-12,
        candidate_median_seconds=0.010,
        speedup=2.0,
        cases=trusted_cases,
    )
    c_pass_faster = CandidateEvaluation(
        candidate_id=uuid4(),
        batch_id=batch_id,
        execution_status="succeeded",
        verification_status="pass",
        max_abs_error=1e-11,
        candidate_median_seconds=0.004,
        speedup=5.0,
        cases=trusted_cases,
    )
    c_pass_untrusted = CandidateEvaluation(
        candidate_id=uuid4(),
        batch_id=batch_id,
        execution_status="succeeded",
        verification_status="pass",
        candidate_median_seconds=0.000000001,
        speedup=999999999.0,
    )

    winner = rank_batch_evaluations([c_fast_wrong, c_timeout, c_pass_slower, c_pass_faster, c_pass_untrusted])
    assert winner == c_pass_faster.candidate_id
    assert c_pass_faster.rank == 1
    assert c_pass_slower.rank == 2
    assert c_fast_wrong.rank is None
    assert c_timeout.rank is None
    assert c_pass_untrusted.rank is None


def test_candidate_response_exposes_only_canonical_measurement_status():
    batch_id = uuid4()
    trusted_cases = [{
        "measurement_method": "host_wall_process",
        "measurement_verified": True,
        "measurement_status": "MEASUREMENT_VERIFIED",
        "reference_measurement_record_sha256": "e" * 64,
        "baseline_measurement_record_sha256": "a" * 64,
        "candidate_measurement_record_sha256": "b" * 64,
    }]
    trusted = CandidateEvaluation(
        candidate_id=uuid4(), batch_id=batch_id, execution_status="succeeded",
        verification_status="pass", cases=trusted_cases, candidate_median_seconds=0.01,
        baseline_median_seconds=0.02, speedup=2.0, rank=1,
    )
    response = _eval_to_response(trusted)
    assert response is not None
    assert response.measurement_status == "MEASUREMENT_VERIFIED"
    assert response.speedup == 2.0

    # Measurement provenance remains valid even when numerical correctness fails.
    incorrect = CandidateEvaluation(
        candidate_id=uuid4(), batch_id=batch_id, execution_status="succeeded",
        verification_status="fail", cases=trusted_cases, candidate_median_seconds=0.001,
        baseline_median_seconds=0.02, speedup=20.0, rank=1,
    )
    incorrect_response = _eval_to_response(incorrect)
    assert incorrect_response is not None
    assert incorrect_response.measurement_status == "MEASUREMENT_VERIFIED"
    assert incorrect_response.speedup is None
    assert incorrect_response.candidate_median_seconds is None
    assert incorrect_response.rank is None

    untrusted = CandidateEvaluation(
        candidate_id=uuid4(), batch_id=batch_id, execution_status="succeeded",
        verification_status="pass", cases=[], candidate_median_seconds=1e-9,
        speedup=999999999.0, rank=1,
    )
    rejected = _eval_to_response(untrusted)
    assert rejected is not None
    assert rejected.measurement_status == "UNVERIFIED"
    assert rejected.speedup is None and rejected.rank is None

    invalid_cases = [{"measurement_status": "MEASUREMENT_FAILED", "measurement_verified": False}]
    invalid = CandidateEvaluation(
        candidate_id=uuid4(), batch_id=batch_id, execution_status="succeeded",
        verification_status="pass", cases=invalid_cases, speedup=100.0,
    )
    invalid_response = _eval_to_response(invalid)
    assert invalid_response is not None
    assert invalid_response.measurement_status == "MEASUREMENT_FAILED"
    assert invalid_response.speedup is None


def test_ranking_returns_none_when_no_candidate_passes_verification():
    batch_id = uuid4()
    c_fail = CandidateEvaluation(
        candidate_id=uuid4(),
        batch_id=batch_id,
        execution_status="succeeded",
        verification_status="fail",
        max_abs_error=1.0,
        candidate_median_seconds=0.001,
    )
    c_err = CandidateEvaluation(
        candidate_id=uuid4(),
        batch_id=batch_id,
        execution_status="failed",
        verification_status="error",
    )
    assert rank_batch_evaluations([c_fail, c_err]) is None
    assert c_fail.rank is None
    assert c_err.rank is None


def test_execute_candidate_batch_preserves_app_error_codes(monkeypatch):
    from types import SimpleNamespace

    from app.core.errors import AppError
    from app.workers import jobs

    monkeypatch.setattr("app.engine.sandbox.require_sandbox", lambda: None)

    batch = SimpleNamespace(
        id=uuid4(),
        status="queued",
        error_code=None,
        error_message=None,
        finished_at=None,
        updated_at=None,
    )

    class FakeSession:
        def __init__(self):
            self.committed = False
            self.added = []

        def get(self, _model, _pk):
            return batch

        def rollback(self):
            pass

        def commit(self):
            self.committed = True

        def close(self):
            pass

        def add(self, value):
            self.added.append(value)

    db = FakeSession()
    monkeypatch.setattr(jobs, "SessionLocal", lambda: db)

    def raise_unconfigured(_db, _batch):
        raise AppError(503, "agnes_unconfigured", "AGNES_API_KEY is not configured on the server.")

    monkeypatch.setattr("app.services.candidates.run_candidate_batch_pipeline", raise_unconfigured)
    jobs.execute_candidate_batch(str(batch.id))
    assert batch.status == "failed"
    assert batch.error_code == "agnes_unconfigured"
    assert "AGNES_API_KEY" in (batch.error_message or "")
    assert db.added == []  # configuration failure means no provider request was made

    batch.status = "queued"
    batch.error_code = None
    batch.error_message = None

    def raise_unauth(_db, _batch):
        raise AppError(502, "agnes_unauthorized", "Agnes rejected the server API key.")

    monkeypatch.setattr("app.services.candidates.run_candidate_batch_pipeline", raise_unauth)
    jobs.execute_candidate_batch(str(batch.id))
    assert batch.status == "failed"
    assert batch.error_code == "agnes_unauthorized"
    assert batch.error_message == "Agnes rejected the server API key."
    assert len(db.added) == 1
    assert db.added[0].request_status == "failed"
    assert db.added[0].usage_status == "usage_unavailable"
    assert db.added[0].input_tokens is None
