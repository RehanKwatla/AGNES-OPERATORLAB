from app.mcp_server import (
    APP_URI,
    list_operators,
    open_operatorlab_workbench,
    verify_and_benchmark_kernel,
    workbench_ui,
)


def test_mcp_list_operators_and_ui_resource():
    all_ops = list_operators()
    assert len(all_ops.structured_content["operators"]) == 15

    exec_ops = list_operators(executable_only=True)
    codes = {op["code"] for op in exec_ops.structured_content["operators"]}
    assert {"sparse-gemm", "blocked-gemm"}.issubset(codes)

    workbench = open_operatorlab_workbench(operator="blocked-gemm")
    assert workbench.structured_content["selected_operator"] == "blocked-gemm"

    html = workbench_ui()
    assert "AGNES OperatorLab" in html
    assert APP_URI.startswith("ui://")


def test_mcp_verify_and_benchmark_kernel_dense_and_catalog_rejection():
    rejected = verify_and_benchmark_kernel(operator="flash-attention")
    assert rejected.is_error is True
    assert rejected.structured_content["execution_status"] == "rejected"

    passed = verify_and_benchmark_kernel(
        operator="blocked-gemm",
        candidate_source="def dense_gemm(A, B):\n    return A @ B\n",
        rows=4,
        cols=4,
        inner=4,
        samples=1,
        warmup=0,
    )
    assert passed.is_error is False
    assert passed.structured_content["execution_status"] == "succeeded"
    assert passed.structured_content["verification_status"] == "pass"
    assert passed.structured_content["max_absolute_error"] <= 1e-6

    tree = verify_and_benchmark_kernel(
        operator="tree-reduction",
        candidate_source="import numpy as np\ndef tree_reduction(values, _unused=None):\n    return np.asarray(np.sum(values))\n",
        rows=16,
        cols=16,
        inner=16,
        samples=1,
        warmup=0,
    )
    assert tree.is_error is False
    assert tree.structured_content["execution_status"] == "succeeded"
    assert tree.structured_content["verification_status"] == "pass"

    scan = verify_and_benchmark_kernel(
        operator="prefix-scan",
        candidate_source="import numpy as np\ndef prefix_scan(values, _unused=None):\n    return np.asarray(np.cumsum(values))\n",
        rows=16,
        cols=16,
        inner=16,
        samples=1,
        warmup=0,
    )
    assert scan.is_error is False
    assert scan.structured_content["execution_status"] == "succeeded"
    assert scan.structured_content["verification_status"] == "pass"

    fft = verify_and_benchmark_kernel(
        operator="radix-4-fft",
        candidate_source="import numpy as np\ndef radix4_fft(values, _unused=None):\n    return np.asarray(np.fft.fft(values))\n",
        rows=16,
        cols=16,
        inner=16,
        samples=1,
        warmup=0,
    )
    assert fft.is_error is False
    assert fft.structured_content["execution_status"] == "succeeded"
    assert fft.structured_content["verification_status"] == "pass"


def test_mcp_legacy_tools_reject_api_url_and_use_configured_base(monkeypatch):
    import inspect
    import httpx
    from app import mcp_server

    for fn in (mcp_server.api_health, mcp_server.api_list_experiments, mcp_server.api_compare_runs):
        assert "api_url" not in inspect.signature(fn).parameters

    monkeypatch.setenv("OPERATORLAB_API_URL", "http://configured.internal:8000")
    monkeypatch.setenv("OPERATORLAB_API_TOKEN", "test-token")
    seen = []

    def fake_get(url, **kwargs):
        seen.append((url, kwargs.get("headers")))
        return httpx.Response(200, json={"status": "ok", "items": []})

    monkeypatch.setattr(httpx, "get", fake_get)

    h = mcp_server.api_health()
    assert h.is_error is False
    ex = mcp_server.api_list_experiments()
    assert ex.is_error is False
    cmp = mcp_server.api_compare_runs("left-1", "right-1")
    assert cmp.is_error is False

    assert seen[0][0] == "http://configured.internal:8000/api/v1/health"
    assert seen[1][0] == "http://configured.internal:8000/api/v1/experiments"
    assert seen[1][1] == {"Authorization": "Bearer test-token"}
    assert seen[2][0] == "http://configured.internal:8000/api/v1/benchmarks/compare"
    assert seen[2][1] == {"Authorization": "Bearer test-token"}


def test_mcp_candidate_tools_success_auth_and_error_paths(monkeypatch):
    import httpx
    from app import mcp_server

    monkeypatch.setenv("OPERATORLAB_API_URL", "http://configured.internal:8000")
    monkeypatch.delenv("OPERATORLAB_API_TOKEN", raising=False)

    # Missing token configuration
    missing = mcp_server.api_generate_candidates("exp-1", "def sparse_gemm(A, B): return A @ B")
    assert missing.is_error is True
    assert "token" in missing.structured_content["error"].lower()

    captured = []

    def fake_post(url, **kwargs):
        captured.append((url, kwargs.get("headers"), kwargs.get("json")))
        return httpx.Response(202, json={"batch_id": "b-1", "status": "queued"})

    monkeypatch.setattr(httpx, "post", fake_post)
    ok = mcp_server.api_generate_candidates("exp-1", "def sparse_gemm(A, B): return A @ B", token="tok-123")
    assert ok.is_error is False
    assert ok.structured_content["batch_id"] == "b-1"
    assert captured[0][0] == "http://configured.internal:8000/api/v1/experiments/exp-1/candidates/generate"
    assert captured[0][1] == {"Authorization": "Bearer tok-123"}

    # Unauthorized response
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(401, json={"error": {"code": "unauthorized"}}))
    unauth = mcp_server.api_generate_candidates("exp-1", "def sparse_gemm(A, B): return A @ B", token="bad")
    assert unauth.is_error is True

    # Timeout
    def raise_timeout(*a, **k):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(httpx, "get", raise_timeout)
    tout = mcp_server.api_get_candidate_batch("b-1", token="tok-123")
    assert tout.is_error is True
    assert "timed out" in tout.structured_content["error"]

    # Invalid JSON
    monkeypatch.setattr(httpx, "get", lambda *a, **k: httpx.Response(200, text="<html>bad</html>"))
    bad_json = mcp_server.api_get_candidate_details("c-1", token="tok-123")
    assert bad_json.is_error is True

    # Backend 500 error
    monkeypatch.setattr(httpx, "get", lambda *a, **k: httpx.Response(500, json={"error": {"code": "internal_error"}}))
    err500 = mcp_server.api_get_candidate_details("c-1", token="tok-123")
    assert err500.is_error is True

    # Successful batch and detail GET
    monkeypatch.setattr(httpx, "get", lambda *a, **k: httpx.Response(200, json={"candidate_id": "c-1"}))
    det = mcp_server.api_get_candidate_details("c-1", token="tok-123")
    assert det.is_error is False
    assert det.structured_content["candidate_id"] == "c-1"
