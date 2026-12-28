import json

import httpx
import pytest

from app.ai.candidate_generator import generate_candidates
from app.ai.prompt_builder import GENERATION_PROMPT_VERSION
from app.ai.response_parser import validate_candidate_ast
from app.ai.schemas import CandidateGenerationRequest
from app.ai.strategy_taxonomy import classify_candidate_strategy
from app.config import get_settings
from app.core.capabilities import OPERATOR_CAPABILITIES, generation_supported_operators
from app.engine.operators.registry import get_operator
from app.engine.runner import run_operator
from app.workers.jobs import DEFAULT_CANDIDATES

EXPECTED_ENABLED = {
    "sparse-gemm",
    "dot-product",
    "layer-normalization",
    "blocked-gemm",
    "tree-reduction",
    "prefix-scan",
    "fir-convolution",
    "finite-difference",
}


def test_capability_registry_matches_expected_8_of_9_coverage():
    assert generation_supported_operators() == EXPECTED_ENABLED
    assert "radix-4-fft" not in generation_supported_operators()


@pytest.mark.parametrize("operator", sorted(EXPECTED_ENABLED))
def test_operator_entry_points_consistent_across_layers(operator):
    cap = OPERATOR_CAPABILITIES[operator]
    binding = get_operator(operator)
    assert cap.entry_point == binding.entry_point
    assert operator in DEFAULT_CANDIDATES
    val = validate_candidate_ast(DEFAULT_CANDIDATES[operator], expected_name=cap.entry_point, expected_args=cap.expected_args)
    assert val.valid is True, f"{operator} default candidate failed AST validation: {val.error}"


@pytest.mark.parametrize(
    "operator,expected_category",
    [
        ("blocked-gemm", "gemm_blas_dispatch"),
        ("tree-reduction", "reduction_numpy_sum"),
        ("prefix-scan", "scan_numpy_cumsum"),
        ("fir-convolution", "fir_numpy_convolve"),
        ("finite-difference", "fd_vectorized_slice"),
    ],
)
def test_newly_enabled_operators_prompt_dispatch_and_taxonomy(monkeypatch, operator, expected_category):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "test-key")
    cap = OPERATOR_CAPABILITIES[operator]
    default_src = DEFAULT_CANDIDATES[operator]

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": f"resp-{operator}",
                "model": settings.agnes_model,
                "choices": [
                    {"index": i, "message": {"content": json.dumps({"source": default_src, "strategy": "canonical"})}}
                    for i in range(5)
                ],
            },
        )

    req = CandidateGenerationRequest(source_code=default_src, function_name=cap.entry_point)  # type: ignore[arg-type]
    result = generate_candidates(req, operator=operator, rows=32, cols=32, inner_dim=32, transport=httpx.MockTransport(handler))
    assert result.batch.prompt_version != GENERATION_PROMPT_VERSION
    assert result.batch.generation_status == "succeeded"
    assert result.batch.generated_candidates == 5

    strat = classify_candidate_strategy(default_src, claimed_note="canonical", operator_code=operator)
    assert strat.category == expected_category


@pytest.mark.parametrize(
    "operator",
    ["blocked-gemm", "tree-reduction", "prefix-scan", "fir-convolution", "finite-difference"],
)
def test_newly_enabled_operators_pass_sandbox_oracle_verification(operator):
    report = run_operator(
        operator,
        rows=16,
        cols=16,
        inner=16,
        density=0.25,
        seed=42,
        dtype="float64",
        atol=1e-8,
        rtol=0.0,
        candidate_source=DEFAULT_CANDIDATES[operator],
        warmup=0,
        samples=1,
    )
    assert report.execution_status == "succeeded"
    assert report.verification_status == "pass"
