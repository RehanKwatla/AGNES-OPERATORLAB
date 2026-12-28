import json
import math
import tracemalloc
import time

import httpx
import pytest
from pydantic import ValidationError

from app.ai.agnes_client import generate_completions, validate_sampling_params
from app.ai.candidate_generator import generate_candidates
from app.ai.schemas import CandidateGenerationRequest
from app.config import get_settings
from app.core.capabilities import OPERATOR_CAPABILITIES, generation_supported_operators
from app.core.errors import AppError

OPERATOR_SOURCES = {
    "sparse-gemm": ("sparse_gemm", "def sparse_gemm(A, B):\n    return A @ B\n"),
    "blocked-gemm": ("dense_gemm", "def dense_gemm(A, B):\n    return A @ B\n"),
    "dot-product": ("dot_product", "def dot_product(a, b):\n    return (a * b).sum()\n"),
    "layer-normalization": ("layer_norm", "def layer_norm(x, eps=1e-5):\n    return (x - x.mean()) / ((x.var() + eps) ** 0.5)\n"),
    "tree-reduction": ("tree_reduction", "import numpy as np\ndef tree_reduction(values, _unused=None):\n    return np.asarray(np.sum(values))\n"),
    "prefix-scan": ("prefix_scan", "import numpy as np\ndef prefix_scan(values, _unused=None):\n    return np.asarray(np.cumsum(values))\n"),
    "fir-convolution": ("fir_convolution", "import numpy as np\ndef fir_convolution(signal, kernel):\n    return np.asarray(np.convolve(signal, kernel, mode='same'))\n"),
    "finite-difference": ("finite_difference", "def finite_difference(values, _unused=None):\n    return (values[2:] - values[:-2]) * 0.5\n"),
}


@pytest.mark.parametrize(
    "temperature,top_p,max_tokens,n",
    [
        (0.7, 0.9, 1024, 5),
        (0.0, 1.0, 1024, 5),
        (0.0, 1e-6, 1, 1),
        (2.0, 1.0, 8192, 10),
    ],
)
def test_validate_sampling_params_accepts_valid_boundaries(temperature, top_p, max_tokens, n):
    validate_sampling_params(temperature=temperature, top_p=top_p, max_tokens=max_tokens, n=n)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"temperature": -0.01, "top_p": 0.9, "max_tokens": 1024, "n": 5},
        {"temperature": 2.01, "top_p": 0.9, "max_tokens": 1024, "n": 5},
        {"temperature": float("nan"), "top_p": 0.9, "max_tokens": 1024, "n": 5},
        {"temperature": float("inf"), "top_p": 0.9, "max_tokens": 1024, "n": 5},
        {"temperature": float("-inf"), "top_p": 0.9, "max_tokens": 1024, "n": 5},
        {"temperature": True, "top_p": 0.9, "max_tokens": 1024, "n": 5},
        {"temperature": None, "top_p": 0.9, "max_tokens": 1024, "n": 5},
        {"temperature": "0.7", "top_p": 0.9, "max_tokens": 1024, "n": 5},
        {"temperature": 0.7, "top_p": 0.0, "max_tokens": 1024, "n": 5},
        {"temperature": 0.7, "top_p": -0.5, "max_tokens": 1024, "n": 5},
        {"temperature": 0.7, "top_p": 1.01, "max_tokens": 1024, "n": 5},
        {"temperature": 0.7, "top_p": float("nan"), "max_tokens": 1024, "n": 5},
        {"temperature": 0.7, "top_p": float("inf"), "max_tokens": 1024, "n": 5},
        {"temperature": 0.7, "top_p": False, "max_tokens": 1024, "n": 5},
        {"temperature": 0.7, "top_p": None, "max_tokens": 1024, "n": 5},
        {"temperature": 0.7, "top_p": 0.9, "max_tokens": 0, "n": 5},
        {"temperature": 0.7, "top_p": 0.9, "max_tokens": 8193, "n": 5},
        {"temperature": 0.7, "top_p": 0.9, "max_tokens": True, "n": 5},
        {"temperature": 0.7, "top_p": 0.9, "max_tokens": 1024.5, "n": 5},
        {"temperature": 0.7, "top_p": 0.9, "max_tokens": 1024, "n": 0},
        {"temperature": 0.7, "top_p": 0.9, "max_tokens": 1024, "n": 11},
        {"temperature": 0.7, "top_p": 0.9, "max_tokens": 1024, "n": True},
    ],
)
def test_validate_sampling_params_rejects_invalid_and_non_finite_values(kwargs):
    with pytest.raises(AppError) as exc_info:
        validate_sampling_params(**kwargs)
    assert exc_info.value.status_code == 422
    assert exc_info.value.code == "invalid_sampling_params"


def test_request_schema_rejects_extra_fields_and_invalid_values():
    fn, src = OPERATOR_SOURCES["sparse-gemm"]
    with pytest.raises(ValidationError):
        CandidateGenerationRequest(source_code=src, function_name=fn, unexpected_field=123)  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        CandidateGenerationRequest(source_code=src, function_name=fn, top_p=float("nan"))
    with pytest.raises(ValidationError):
        CandidateGenerationRequest(source_code=src, function_name=fn, temperature=float("inf"))


def test_payload_propagates_locked_nucleus_sampling_config(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "test-key")
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured.append(body)
        return httpx.Response(
            200,
            json={
                "id": "resp-1",
                "model": settings.agnes_model,
                "choices": [
                    {"index": i, "message": {"content": json.dumps({"source": f"def sparse_gemm(A, B):\n    v={i}\n    return A @ B\n", "strategy": f"s{i}"})}}
                    for i in range(5)
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 50},
            },
        )

    req = CandidateGenerationRequest(source_code=OPERATOR_SOURCES["sparse-gemm"][1])
    result = generate_candidates(req, operator="sparse-gemm", rows=16, cols=16, inner_dim=16, density=0.2, transport=httpx.MockTransport(handler))
    assert len(captured) == 1
    assert captured[0]["n"] == 5
    assert captured[0]["top_p"] == 0.9
    assert captured[0]["temperature"] == 0.7
    assert captured[0]["max_tokens"] == 4096
    assert result.batch.generated_candidates == 5
    assert result.batch.fallback_used is False


def test_partial_choices_between_2_and_n_minus_1_triggers_top_up_fallback(monkeypatch):
    """Regression test: if provider returns 2 choices for n=5, top up remaining 3 via fallback."""
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "test-key")
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        body = json.loads(request.content.decode("utf-8"))
        if "n" in body:
            # Provider caps response at 2 choices despite n=5.
            return httpx.Response(
                200,
                json={
                    "id": "probe-2",
                    "model": settings.agnes_model,
                    "choices": [
                        {"index": 0, "message": {"content": json.dumps({"source": "def sparse_gemm(A, B):\n    x=0\n    return A @ B\n"})}},
                        {"index": 1, "message": {"content": json.dumps({"source": "def sparse_gemm(A, B):\n    x=1\n    return A @ B\n"})}},
                    ],
                },
            )
        idx = call_count
        return httpx.Response(
            200,
            json={
                "id": f"fb-{idx}",
                "model": settings.agnes_model,
                "choices": [
                    {"index": 0, "message": {"content": json.dumps({"source": f"def sparse_gemm(A, B):\n    x={idx}\n    return A @ B\n"})}},
                ],
            },
        )

    multi = generate_completions(
        [{"role": "user", "content": "optimize"}],
        temperature=0.7,
        top_p=0.9,
        max_tokens=1024,
        n=5,
        transport=httpx.MockTransport(handler),
    )
    assert multi.fallback_used is True
    assert call_count == 4  # 1 probe (2 choices) + 3 fallback calls (1 choice each)
    total_choices = sum(len(r.choices) for r in multi.records)
    assert total_choices == 5
    assert "2 choice(s)" in (multi.unsupported_n_reason or "")


def test_unsupported_n_http_400_falls_back_to_five_requests(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "test-key")
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        body = json.loads(request.content.decode("utf-8"))
        if "n" in body:
            return httpx.Response(400, json={"error": {"message": "Parameter 'n' is unsupported."}})
        return httpx.Response(
            200,
            json={
                "id": f"fb-{call_count}",
                "model": settings.agnes_model,
                "choices": [{"index": 0, "message": {"content": "ok"}}],
            },
        )

    multi = generate_completions(
        [{"role": "user", "content": "optimize"}],
        temperature=0.7,
        top_p=0.9,
        max_tokens=1024,
        n=5,
        transport=httpx.MockTransport(handler),
    )
    assert multi.fallback_used is True
    assert call_count == 6  # 1 rejected probe + 5 single requests
    assert sum(len(r.choices) for r in multi.records) == 5
    assert len(multi.telemetry_records) == 6
    assert multi.telemetry_records[0].error_code == "agnes_unsupported_n"
    assert multi.telemetry_records[0].response_id is None


@pytest.mark.parametrize("operator", sorted(generation_supported_operators()))
def test_all_supported_operators_generate_cleanly(monkeypatch, operator):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "test-key")
    fn_name, src = OPERATOR_SOURCES[operator]
    assert OPERATOR_CAPABILITIES[operator].entry_point == fn_name

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": f"resp-{operator}",
                "model": settings.agnes_model,
                "choices": [
                    {
                        "index": i,
                        "message": {
                            "content": json.dumps({
                                "source": f"def {fn_name}(a, b):\n    _v = {i}\n    return a\n",
                                "strategy": f"strat-{i}",
                            })
                        },
                    }
                    for i in range(5)
                ],
                "usage": {"prompt_tokens": 12, "completion_tokens": 60},
            },
        )

    req = CandidateGenerationRequest(source_code=src, function_name=fn_name)  # type: ignore[arg-type]
    result = generate_candidates(
        req,
        operator=operator,
        rows=32,
        cols=32,
        inner_dim=32,
        density=0.25,
        transport=httpx.MockTransport(handler),
    )
    assert result.batch.operator == operator
    assert result.batch.function_name == fn_name
    assert result.batch.generation_status == "succeeded"
    assert result.batch.unique_candidates == 5


def test_client_side_nucleus_sampling_overhead_is_bounded(monkeypatch):
    """Sanity check: client-side dispatch + JSON parse + AST validate + dedup overhead."""
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "test-key")
    payload = {
        "id": "bench-resp",
        "model": settings.agnes_model,
        "choices": [
            {
                "index": i,
                "message": {
                    "content": json.dumps({
                        "source": f"def sparse_gemm(A, B):\n    k = {i}\n    return A @ B\n",
                        "strategy": f"s{i}",
                    })
                },
            }
            for i in range(5)
        ],
        "usage": {"prompt_tokens": 20, "completion_tokens": 100},
    }

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    req = CandidateGenerationRequest(source_code=OPERATOR_SOURCES["sparse-gemm"][1])
    tracemalloc.start()
    t0 = time.perf_counter()
    for _ in range(10):
        res = generate_candidates(req, operator="sparse-gemm", rows=32, cols=32, inner_dim=32, density=0.2, transport=httpx.MockTransport(handler))
        assert res.batch.unique_candidates == 5
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert math.isfinite(elapsed_ms) and elapsed_ms < 10_000.0
    assert peak < 50 * 1024 * 1024
