import json
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from app.ai.analysis_schemas import IntelligentAnalysisRequest
from app.ai.intelligent_analyzer import analyze_code_intelligent
from app.ai.static_analyzer import analyze_code_static
from app.config import get_settings


def test_static_analyzer_detects_all_four_executable_operators():
    sparse = analyze_code_static(
        "import numpy as np\n"
        "def sparse_gemm(A, B):\n"
        "    out = np.zeros((A.shape[0], B.shape[1]))\n"
        "    for i in range(A.shape[0]):\n"
        "        for k in range(A.shape[1]):\n"
        "            for j in range(B.shape[1]):\n"
        "                out[i, j] += A[i, k] * B[k, j]\n"
        "    return out.toarray()\n"
    )
    assert sparse.operator_code == "sparse-gemm"
    assert sparse.executable is True
    assert sparse.candidate_generation_supported is True
    assert sparse.loop_nesting_depth == 3
    assert any(f.category == "loop" for f in sparse.findings)
    assert any(f.category == "memory" for f in sparse.findings)
    assert any(s.id == "sparse-csr-preservation" for s in sparse.recommended_strategies)
    assert all(f.measured is False for f in sparse.findings)

    dense = analyze_code_static("def dense_gemm(A, B):\n    return A @ B\n")
    assert dense.operator_code == "blocked-gemm"
    assert dense.executable is True
    assert dense.candidate_generation_supported is False
    assert any(s.category == "blocking_tiling" for s in dense.recommended_strategies)

    dot = analyze_code_static("import numpy as np\ndef dot_product(a, b):\n    return np.dot(a, b)\n")
    assert dot.operator_code == "dot-product"
    assert dot.executable is True
    assert dot.complexity_estimate == "O(n)"

    ln = analyze_code_static("import numpy as np\ndef layer_norm(x, eps):\n    return (x - np.mean(x)) / np.sqrt(np.var(x) + eps)\n")
    assert ln.operator_code == "layer-normalization"
    assert ln.executable is True


def test_static_analyzer_handles_syntax_error_and_unknown_operator():
    bad = analyze_code_static("def sparse_gemm(A, B)\n    return A @ B\n")
    assert bad.executable is False
    assert bad.findings[0].category == "syntax"

    unknown = analyze_code_static("def mystery(x):\n    return x + 1\n")
    assert unknown.operator_code is None
    assert unknown.executable is False
    assert unknown.suggested_experiment is None


def test_intelligent_analyzer_fallback_and_malformed_and_success(monkeypatch):
    settings = get_settings()
    req = IntelligentAnalysisRequest(source_code="def sparse_gemm(A, B):\n    return A @ B\n", use_ai=True)

    # No API key -> graceful static-only response
    monkeypatch.setattr(settings, "agnes_api_key", "")
    unavail = analyze_code_intelligent(req)
    assert unavail.ai_status == "unavailable"
    assert unavail.measured is False
    assert unavail.static.operator_code == "sparse-gemm"

    # Malformed AI JSON -> graceful fallback
    monkeypatch.setattr(settings, "agnes_api_key", "mock-key")
    bad_transport = httpx.MockTransport(
        lambda _r: httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]})
    )
    malformed = analyze_code_intelligent(req, transport=bad_transport)
    assert malformed.ai_status == "malformed"
    assert malformed.measured is False

    # Valid AI JSON response
    ok_payload = {
        "summary": "CSR matmul already uses compiled SciPy routines.",
        "bottleneck_analysis": ["Memory bandwidth may dominate at low density."],
        "optimization_recommendations": ["Benchmark across multiple densities."],
        "trade_offs": ["Larger caches reduce misses but increase allocation."],
        "uncertainty_note": "Hypothesis only; requires sandbox verification.",
    }
    ok_transport = httpx.MockTransport(
        lambda _r: httpx.Response(
            200,
            json={"model": "agnes-2.5-flash", "choices": [{"message": {"content": json.dumps(ok_payload)}}]},
        )
    )
    ok = analyze_code_intelligent(req, transport=ok_transport)
    assert ok.ai_status == "completed"
    assert ok.measured is False
    assert ok.ai_summary == ok_payload["summary"]


def test_analysis_code_api_requires_auth_and_works(database, monkeypatch):
    from app.main import app

    client = TestClient(app)
    no_auth = client.post("/api/v1/analysis/code", json={"source_code": "def sparse_gemm(A, B):\n    return A @ B\n"})
    assert no_auth.status_code == 401

    reg = client.post(
        "/api/v1/auth/register",
        json={"email": f"p2-{uuid4().hex[:8]}@example.com", "password": "strong-password-123", "display_name": "P2"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    ok = client.post(
        "/api/v1/analysis/code",
        json={"source_code": "def dot_product(a, b):\n    return sum(x * y for x, y in zip(a, b))\n", "use_ai": False},
        headers=headers,
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["static"]["operator_code"] == "dot-product"
    assert body["ai_status"] == "skipped"
    assert body["measured"] is False
