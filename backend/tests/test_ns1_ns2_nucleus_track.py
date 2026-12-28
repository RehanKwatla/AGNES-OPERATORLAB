import json

import httpx
import pytest

from app.ai.agnes_client import generate_completions
from app.ai.candidate_generator import generate_candidates
from app.ai.prompt_builder import (
    MASTER_OPTIMIZATION_SYSTEM_PROMPT,
    OPERATOR_PROMPT_SPECS,
    build_operator_generation_messages,
)
from app.ai.response_parser import validate_candidate_ast
from app.ai.schemas import CandidateGenerationRequest
from app.config import get_settings
from app.core.capabilities import generation_supported_operators
from app.engine.operators.registry import get_operator
from app.workers.jobs import DEFAULT_CANDIDATES

ALL_NINE = (
    "sparse-gemm",
    "dot-product",
    "layer-normalization",
    "blocked-gemm",
    "tree-reduction",
    "prefix-scan",
    "radix-4-fft",
    "fir-convolution",
    "finite-difference",
)


def test_all_nine_operators_have_structured_prompt_specs():
    assert set(OPERATOR_PROMPT_SPECS.keys()) == set(ALL_NINE)
    assert "JSON only" in MASTER_OPTIMIZATION_SYSTEM_PROMPT
    assert "algorithmic diversity" in MASTER_OPTIMIZATION_SYSTEM_PROMPT


@pytest.mark.parametrize("operator", ALL_NINE)
def test_operator_prompt_contracts_match_registry_and_defaults(operator):
    spec = OPERATOR_PROMPT_SPECS[operator]
    binding = get_operator(operator)
    assert spec["entry_point"] == binding.entry_point
    assert operator in DEFAULT_CANDIDATES
    val = validate_candidate_ast(DEFAULT_CANDIDATES[operator], expected_name=binding.entry_point, expected_args=2)
    assert val.valid is True, f"{operator} default failed AST: {val.error}"

    version, msgs = build_operator_generation_messages(
        operator,
        source=DEFAULT_CANDIDATES[operator],
        rows=32,
        cols=32,
        inner_dim=32,
        density=0.25,
        dtype="float64",
    )
    assert version == spec["prompt_version"]
    assert len(msgs) == 2
    assert msgs[0]["role"] == "system"
    assert msgs[1]["role"] == "user"
    assert str(spec["signature"]) in msgs[0]["content"]
    assert "JSON only" in msgs[0]["content"]
    assert "<SOURCE_CODE>" in msgs[1]["content"]


def test_radix4_fft_prompt_documents_arbitrary_n_and_stays_disabled_in_capabilities():
    assert "radix-4-fft" not in generation_supported_operators()
    _ver, msgs = build_operator_generation_messages("radix-4-fft", source=DEFAULT_CANDIDATES["radix-4-fft"], rows=16)
    assert "arbitrary" in msgs[0]["content"].lower()
    assert "np.fft.fft" in msgs[0]["content"]


@pytest.mark.parametrize("initial_count", [2, 3, 4])
def test_partial_choices_top_up_only_missing_candidates_without_duplicates(monkeypatch, initial_count):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "mock-key")
    fallback_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal fallback_calls
        body = json.loads(request.content.decode("utf-8"))
        if "n" in body:
            assert body["n"] == 5
            assert body["top_p"] == 0.9
            assert body["temperature"] == 0.7
            assert body["max_tokens"] == 1024
            return httpx.Response(
                200,
                json={
                    "id": "probe",
                    "model": settings.agnes_model,
                    "choices": [
                        {"index": i, "message": {"content": json.dumps({"source": f"def dot_product(a, b):\n    x={i}\n    return (a*b).sum()\n"})}}
                        for i in range(initial_count)
                    ],
                },
            )
        fallback_calls += 1
        return httpx.Response(
            200,
            json={
                "id": f"fb-{fallback_calls}",
                "model": settings.agnes_model,
                "choices": [
                    {"index": 0, "message": {"content": json.dumps({"source": f"def dot_product(a, b):\n    y={fallback_calls}\n    return (a*b).sum()\n"})}}
                ],
            },
        )

    multi = generate_completions(
        [{"role": "user", "content": "opt"}],
        temperature=0.7,
        top_p=0.9,
        max_tokens=1024,
        n=5,
        transport=httpx.MockTransport(handler),
    )
    assert fallback_calls == 5 - initial_count
    assert multi.fallback_used is True
    assert sum(len(r.choices) for r in multi.records) == 5


def test_single_response_five_choices_does_not_double_count_tokens(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "mock-key")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "single-5",
                "model": settings.agnes_model,
                "choices": [
                    {"index": i, "message": {"content": json.dumps({"source": f"def dot_product(a, b):\n    v={i}\n    return (a*b).sum()\n"})}}
                    for i in range(5)
                ],
                "usage": {"prompt_tokens": 100, "completion_tokens": 500},
            },
        )

    req = CandidateGenerationRequest(source_code=DEFAULT_CANDIDATES["dot-product"], function_name="dot_product", max_tokens=1024)
    res = generate_candidates(req, operator="dot-product", rows=64, transport=httpx.MockTransport(handler))
    prompt_sum = sum(c.prompt_tokens or 0 for c in res.batch.candidates)
    assert prompt_sum == 0  # provider request totals are not attributed to an arbitrary choice
    assert len(res.provider_usage) == 1
    assert res.provider_usage[0].input_tokens == 100
    assert res.provider_usage[0].output_tokens == 500
    assert res.provider_usage[0].candidate_ids == [candidate.candidate_id for candidate in res.batch.candidates]
    assert res.provider_usage[0].usage_status == "reported"
    assert res.batch.generated_candidates == 5
