import json
from uuid import uuid4

import httpx
import pytest

from app.ai.agnes_client import generate_completions
from app.ai.candidate_generator import generate_candidates
from app.ai.response_parser import extract_candidate_payload, validate_candidate_ast
from app.ai.schemas import CandidateGenerationRequest
from app.config import get_settings
from app.core.errors import AppError
from app.models.candidate import CandidateEvaluation
from app.services.candidates import rank_batch_evaluations

SPARSE_BASE = "def sparse_gemm(A, B):\n    return A @ B\n"


@pytest.mark.parametrize(
    "raw,expected_error",
    [
        ("", True),
        ("   \n\t  ", True),
        ("plain text without json or fences", True),
        ('{"not_source": "x"}', True),
        ('{"source": 123}', False),
    ],
)
def test_extract_candidate_payload_handles_malformed_and_edge_inputs(raw, expected_error):
    if expected_error:
        with pytest.raises(ValueError):
            extract_candidate_payload(raw)
    else:
        src, _note = extract_candidate_payload(raw)
        assert isinstance(src, str)


def test_extract_candidate_payload_multiple_fenced_blocks_takes_first_python_block():
    text = (
        "Here is attempt 1:\n"
        "```python\ndef sparse_gemm(A, B):\n    return A @ B\n```\n"
        "And attempt 2:\n"
        "```python\ndef sparse_gemm(A, B):\n    return A.dot(B)\n```\n"
    )
    src, note = extract_candidate_payload(text)
    assert note is None
    assert "A @ B" in src
    assert "A.dot(B)" not in src
    assert validate_candidate_ast(src, "sparse_gemm", 2).valid is True


def test_validate_candidate_ast_rejects_malformed_missing_and_wrong_arity():
    assert validate_candidate_ast("def sparse_gemm(A, B)\n    return A @ B\n").status == "invalid_syntax"
    assert validate_candidate_ast("def other(A, B):\n    return A @ B\n").status == "invalid_signature"
    assert validate_candidate_ast("def sparse_gemm(A):\n    return A\n").status == "invalid_signature"
    assert validate_candidate_ast("   ").status == "empty"


def test_unexpected_provider_response_structure_fails_safely(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "test-key")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "weird", "choices": "not-a-list"})

    req = CandidateGenerationRequest(source_code=SPARSE_BASE)
    res = generate_candidates(req, operator="sparse-gemm", rows=16, cols=16, inner_dim=16, density=0.2, transport=httpx.MockTransport(handler))
    assert res.batch.generation_status == "failed"
    assert res.batch.generated_candidates == 0
    assert res.batch.unique_candidates == 0


def test_provider_retries_429_and_500_without_duplicating_candidates(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "test-key")
    monkeypatch.setattr("app.ai.error_handler.time.sleep", lambda _s: None)
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, json={"error": {"message": "rate limited"}})
        if attempts == 2:
            return httpx.Response(500, json={"error": {"message": "transient error"}})
        return httpx.Response(
            200,
            json={
                "id": "ok-after-retry",
                "model": settings.agnes_model,
                "choices": [
                    {"index": i, "message": {"content": json.dumps({"source": f"def sparse_gemm(A, B):\n    v={i}\n    return A @ B\n"})}}
                    for i in range(5)
                ],
            },
        )

    req = CandidateGenerationRequest(source_code=SPARSE_BASE)
    res = generate_candidates(req, operator="sparse-gemm", rows=16, cols=16, inner_dim=16, density=0.2, transport=httpx.MockTransport(handler))
    assert attempts == 3
    assert res.batch.generation_status == "succeeded"
    assert res.batch.generated_candidates == 5
    assert res.batch.unique_candidates == 5
    assert len(res.batch.candidates) == 5
    assert len(res.provider_usage) == 1
    assert res.provider_usage[0].request_status == "succeeded"
    assert res.provider_usage[0].retry_count == 2
    assert res.provider_usage[0].usage_status == "partial"  # provider did not report usage; retry costs are unknown


@pytest.mark.parametrize(
    "status_code,expected_code,expected_attempts",
    [
        (401, "agnes_unauthorized", 1),
        (400, "agnes_error", 1),
        (503, "agnes_unavailable", 3),
    ],
)
def test_provider_error_codes_and_retry_counts(monkeypatch, status_code, expected_code, expected_attempts):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "test-key")
    monkeypatch.setattr("app.ai.error_handler.time.sleep", lambda _s: None)
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(status_code, json={"error": {"message": "boom"}})

    with pytest.raises(AppError) as exc_info:
        generate_completions([{"role": "user", "content": "hi"}], n=5, transport=httpx.MockTransport(handler))
    assert exc_info.value.code == expected_code
    assert exc_info.value.details["retry_count"] == expected_attempts - 1
    assert attempts == expected_attempts


def test_provider_timeout_retries_then_raises_agnes_timeout(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "test-key")
    monkeypatch.setattr("app.ai.error_handler.time.sleep", lambda _s: None)
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("timed out")

    with pytest.raises(AppError) as exc_info:
        generate_completions([{"role": "user", "content": "hi"}], n=5, transport=httpx.MockTransport(handler))
    assert exc_info.value.code == "agnes_timeout"
    assert attempts == 3


def test_ranking_is_deterministic_and_breaks_ties_by_lower_error():
    batch_id = uuid4()
    id_a, id_b, id_fail = uuid4(), uuid4(), uuid4()
    trusted_cases = [{
        "measurement_method": "host_wall_process",
        "measurement_verified": True,
        "measurement_status": "MEASUREMENT_VERIFIED",
        "reference_measurement_record_sha256": "f" * 64,
        "baseline_measurement_record_sha256": "c" * 64,
        "candidate_measurement_record_sha256": "d" * 64,
    }]

    def make_evals():
        return [
            CandidateEvaluation(
                candidate_id=id_fail,
                batch_id=batch_id,
                execution_status="succeeded",
                verification_status="fail",
                candidate_median_seconds=0.00001,
                max_abs_error=1.0,
                speedup=99.0,
            ),
            CandidateEvaluation(
                candidate_id=id_b,
                batch_id=batch_id,
                execution_status="succeeded",
                verification_status="pass",
                candidate_median_seconds=0.005,
                max_abs_error=1e-9,
                speedup=2.0,
                cases=trusted_cases,
            ),
            CandidateEvaluation(
                candidate_id=id_a,
                batch_id=batch_id,
                execution_status="succeeded",
                verification_status="pass",
                candidate_median_seconds=0.005,
                max_abs_error=1e-12,
                speedup=2.0,
                cases=trusted_cases,
            ),
        ]

    for _ in range(5):
        evals = make_evals()
        winner = rank_batch_evaluations(evals)
        assert winner == id_a
        by_id = {e.candidate_id: e for e in evals}
        assert by_id[id_a].rank == 1
        assert by_id[id_b].rank == 2
        assert by_id[id_fail].rank is None


def test_reasoning_truncation_diagnostic_does_not_leak_reasoning_content(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "test-key")
    secret_thought = "PRIVATE_INTERNAL_REASONING_TEXT"

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "reason-trunc",
                "model": settings.agnes_model,
                "choices": [
                    {
                        "index": i,
                        "finish_reason": "length",
                        "message": {"role": "assistant", "content": "", "reasoning_content": secret_thought},
                    }
                    for i in range(5)
                ],
                "usage": {"prompt_tokens": 50, "completion_tokens": 5120},
            },
        )

    req = CandidateGenerationRequest(source_code=SPARSE_BASE, max_tokens=1024)
    res = generate_candidates(req, operator="sparse-gemm", rows=16, cols=16, inner_dim=16, density=0.2, transport=httpx.MockTransport(handler))
    assert res.batch.generation_status == "failed"
    for cand in res.batch.candidates:
        assert cand.error_code == "agnes_malformed"
        assert "finish_reason='length'" in (cand.error_message or "")
        assert "reasoning_content" in (cand.error_message or "")
        assert secret_thought not in (cand.error_message or "")


def test_agnes_timeout_default_accommodates_live_reasoning_batches():
    from app.config import Settings

    cfg = Settings(database_url="sqlite:///:memory:", jwt_secret="unit-test-secret-12345")
    assert cfg.agnes_timeout_seconds == 60.0
