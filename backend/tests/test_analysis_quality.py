import time

import httpx
import pytest

from app.ai.analysis_schemas import IntelligentAnalysisRequest
from app.ai.intelligent_analyzer import analyze_code_intelligent
from app.ai.static_analyzer import analyze_code_static
from app.config import get_settings
from app.core.errors import AppError


def test_comments_and_strings_do_not_cause_false_positive_sparse_detection():
    src = '''
def dense_gemm(A, B):
    """Unlike csr_matrix or .indptr formats, this operates on dense arrays."""
    # Never call .toarray() or np.zeros() here
    return A @ B
'''
    res = analyze_code_static(src)
    assert res.operator_code == "blocked-gemm"
    assert res.detected_operator == "Blocked GEMM"
    assert all(s.id != "sparse-csr-preservation" for s in res.recommended_strategies)
    assert all(f.category != "memory" for f in res.findings)
    assert all(f.category != "data_structure" for f in res.findings)


def test_missing_args_and_nested_functions_handled_accurately():
    src = '''
def sparse_gemm(A):
    def helper(x, y):
        return x * y
    return helper(A, A)
'''
    res = analyze_code_static(src)
    assert res.operator_code == "sparse-gemm"
    assert res.function_name == "sparse_gemm"
    assert res.parameters == ["A"]
    assert any(f.category == "signature" for f in res.findings)


def test_strategy_relevance_across_all_four_operators():
    dense = analyze_code_static("def dense_gemm(A, B):\n    return A @ B\n")
    assert all(s.id != "sparse-csr-preservation" for s in dense.recommended_strategies)

    dot = analyze_code_static("import numpy as np\ndef dot_product(a, b):\n    return np.dot(a, b)\n")
    assert all(s.id != "sparse-csr-preservation" for s in dot.recommended_strategies)
    assert all(s.category != "parallelization" for s in dot.recommended_strategies)

    ln = analyze_code_static("import numpy as np\ndef layer_norm(x, eps):\n    return x / eps\n")
    assert all(s.id != "sparse-csr-preservation" for s in ln.recommended_strategies)
    assert all(s.category != "parallelization" for s in ln.recommended_strategies)


def test_static_analysis_latency_on_large_source_file():
    lines = ["def dense_gemm(A, B):"] + [f"    # padding comment {i}" for i in range(2500)] + ["    return A @ B"]
    large_src = "\n".join(lines)
    assert len(large_src) > 60_000

    started = time.perf_counter()
    res = analyze_code_static(large_src)
    elapsed_ms = (time.perf_counter() - started) * 1000
    assert res.operator_code == "blocked-gemm"
    assert elapsed_ms < 500.0


def test_ai_timeout_propagates_cleanly(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "mock-key")
    monkeypatch.setattr("app.ai.error_handler.time.sleep", lambda *_a, **_k: None)

    def raise_timeout(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout")

    req = IntelligentAnalysisRequest(source_code="def sparse_gemm(A, B):\n    return A @ B\n", use_ai=True)
    with pytest.raises(AppError) as caught:
        analyze_code_intelligent(req, transport=httpx.MockTransport(raise_timeout))
    assert caught.value.code == "agnes_timeout"
