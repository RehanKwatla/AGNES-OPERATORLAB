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

    fir = verify_and_benchmark_kernel(
        operator="fir-convolution",
        candidate_source="import numpy as np\ndef fir_convolution(signal, kernel):\n    return np.asarray(np.convolve(signal, kernel, mode='same'))\n",
        rows=32,
        cols=32,
        inner=32,
        samples=1,
        warmup=0,
    )
    assert fir.is_error is False
    assert fir.structured_content["execution_status"] == "succeeded"
    assert fir.structured_content["verification_status"] == "pass"

    fd = verify_and_benchmark_kernel(
        operator="finite-difference",
        candidate_source="import numpy as np\ndef finite_difference(values, _unused=None):\n    return (values[2:] - values[:-2]) * 0.5\n",
        rows=32,
        cols=32,
        inner=32,
        samples=1,
        warmup=0,
    )
    assert fd.is_error is False
    assert fd.structured_content["execution_status"] == "succeeded"
    assert fd.structured_content["verification_status"] == "pass"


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


def test_mcp_workflow_tools_and_human_approval_gate(monkeypatch):
    import asyncio
    import httpx
    from app import mcp_server

    # Verify all Phase 2 tools are registered on the MCP server
    tools = asyncio.run(mcp_server.mcp.list_tools())
    names = {t.name for t in tools}
    required = {
        "check_backend",
        "list_operators",
        "create_experiment",
        "analyze_code",
        "suggest_optimization",
        "submit_candidate",
        "review_candidate",
        "run_experiment",
        "get_run_status",
        "get_results",
        "cancel_run",
        "get_history",
    }
    assert required.issubset(names), f"Missing tools: {required - names}"

    # Human confirmation invariant: self-approval MUST be blocked if backend has no out-of-band human approval
    def fake_unapproved(method, url, **kwargs):
        if url.endswith("/api/v1/sources/src-1/review") and method == "GET":
            return httpx.Response(200, json={"source_id": "src-1", "experiment_id": "exp-1", "decision": "pending", "approval_valid": False, "candidate_sha256": "abc"})
        return httpx.Response(404, json={"error": "unexpected"})

    monkeypatch.setattr(httpx, "request", fake_unapproved)
    blocked = mcp_server.review_candidate("src-1", "approved", human_confirmed=True, token="tok")
    assert blocked.is_error is True
    assert blocked.structured_content["approval_status"] == "awaiting_human_approval"
    assert blocked.structured_content["self_approval_blocked"] is True

    req_stat = mcp_server.review_candidate("src-1", "request_approval", token="tok")
    assert req_stat.is_error is False
    assert req_stat.structured_content["approval_status"] == "awaiting_human_approval"

    # Invalid decision rejected
    bad_dec = mcp_server.review_candidate("src-1", "maybe", human_confirmed=True, token="tok")
    assert bad_dec.is_error is True

    # Catalog-only operator rejected on create_experiment
    def fake_request_catalog(method, url, **kwargs):
        if url.endswith("/api/v1/operators"):
            return httpx.Response(200, json={"items": [{"id": "op-2", "code": "flash-attention", "executable": False}]})
        return httpx.Response(404, json={"error": "unexpected"})

    monkeypatch.setattr(httpx, "request", fake_request_catalog)
    cat_rej = mcp_server.create_experiment(
        name="Unsupported",
        operator_code="flash-attention",
        baseline_source="def f(): pass",
        token="tok",
    )
    assert cat_rej.is_error is True
    assert "catalog-only" in cat_rej.structured_content["error"].lower()

    # Full happy-path + verification-failure speedup withholding + cancellation + disconnection
    def fake_request_ok(method, url, **kwargs):
        if url.endswith("/api/v1/health"):
            return httpx.Response(200, json={"status": "ok", "agnes_configured": True})
        if url.endswith("/api/v1/operators"):
            return httpx.Response(200, json={"items": [{"id": "op-1", "code": "sparse-gemm", "executable": True}]})
        if url.endswith("/api/v1/projects") and method == "GET":
            return httpx.Response(200, json={"items": [{"id": "proj-1", "name": "Default"}]})
        if url.endswith("/api/v1/experiments") and method == "POST":
            return httpx.Response(201, json={"id": "exp-1", "operator_code": "sparse-gemm"})
        if url.endswith("/api/v1/analysis/code"):
            return httpx.Response(200, json={"ai_summary": "Loop bound", "measured": False})
        if url.endswith("/api/v1/experiments/exp-1/suggestions"):
            return httpx.Response(200, json={"source_id": "src-2", "content": "def sparse_gemm(A, B): return A @ B"})
        if url.endswith("/api/v1/experiments/exp-1/candidate"):
            return httpx.Response(200, json={"id": "exp-1", "sources": []})
        if url.endswith("/api/v1/sources/src-2/review") and method == "GET":
            return httpx.Response(200, json={"source_id": "src-2", "experiment_id": "exp-1", "decision": "approved", "approval_valid": True, "candidate_sha256": "sha2"})
        if url.endswith("/api/v1/runs") and method == "POST":
            return httpx.Response(201, json={"id": "run-1", "status": "queued"})
        if url.endswith("/api/v1/runs/run-1/status"):
            return httpx.Response(200, json={"id": "run-1", "status": "succeeded"})
        if url.endswith("/api/v1/runs/run-fail/results"):
            return httpx.Response(
                200,
                json={
                    "run": {"id": "run-fail", "status": "succeeded"},
                    "verification": {"status": "fail", "max_abs_error": 5.0},
                    "benchmark": {"speedup": 99.0, "runtime_improvement_percent": 98.0},
                },
            )
        if url.endswith("/api/v1/runs/run-1/cancel"):
            return httpx.Response(200, json={"id": "run-1", "status": "failed"})
        if url.endswith("/api/v1/history"):
            return httpx.Response(200, json={"items": [{"experiment_id": "exp-1"}], "total": 1})
        return httpx.Response(404, json={"error": "not found"})

    monkeypatch.setattr(httpx, "request", fake_request_ok)

    assert mcp_server.check_backend().is_error is False
    created = mcp_server.create_experiment("Exp", "sparse-gemm", "def sparse_gemm(A, B): pass", token="tok")
    assert created.is_error is False
    assert created.structured_content["id"] == "exp-1"

    analyzed = mcp_server.analyze_code(source_code="def sparse_gemm(A, B): pass", token="tok")
    assert analyzed.is_error is False
    assert analyzed.structured_content["measured"] is False

    sug = mcp_server.suggest_optimization("exp-1", token="tok")
    assert sug.is_error is False
    assert sug.structured_content["requires_human_review"] is True

    sub = mcp_server.submit_candidate("exp-1", "def sparse_gemm(A, B): return A @ B", token="tok")
    assert sub.is_error is False

    rev = mcp_server.review_candidate("src-2", "approved", human_confirmed=True, token="tok")
    assert rev.is_error is False

    run = mcp_server.run_experiment("exp-1", token="tok")
    assert run.is_error is False

    st = mcp_server.get_run_status("run-1", token="tok")
    assert st.is_error is False

    # Failed verification MUST withhold speedup even if benchmark object contained a number
    fail_res = mcp_server.get_results("run-fail", token="tok")
    assert fail_res.is_error is False
    assert fail_res.structured_content["benchmark"]["speedup"] is None

    can = mcp_server.cancel_run("run-1", token="tok")
    assert can.is_error is False

    hist = mcp_server.get_history(token="tok")
    assert hist.is_error is False

    # Backend disconnection handling
    def raise_connect(*a, **k):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx, "request", raise_connect)
    disc = mcp_server.check_backend()
    assert disc.is_error is True
    assert "connection refused" in disc.structured_content["error"].lower()


def test_mcp_section3_tools_and_best_candidate_gate(monkeypatch):
    import asyncio
    import httpx
    from app import mcp_server

    tools = asyncio.run(mcp_server.mcp.list_tools())
    names = {t.name for t in tools}
    section3 = {
        "list_operators",
        "get_operator_details",
        "analyze_code",
        "generate_candidates",
        "get_candidates",
        "compare_candidates",
        "request_approval",
        "run_benchmark",
        "verify_candidate",
        "get_experiment_status",
        "get_best_candidate",
        "get_experiment_report",
    }
    assert section3.issubset(names), f"Missing Section 3 tools: {section3 - names}"
    assert len(names) == 32

    det = mcp_server.get_operator_details("sparse-gemm")
    assert det.is_error is False
    assert det.structured_content["entry_point"] == "sparse_gemm"
    assert det.structured_content["executable"] is True

    bad_det = mcp_server.get_operator_details("does-not-exist")
    assert bad_det.is_error is True

    def fake_request(method, url, **kwargs):
        if url.endswith("/api/v1/candidates/batches/b-pass"):
            return httpx.Response(
                200,
                json={
                    "batch_id": "b-pass",
                    "has_valid_winner": True,
                    "winner_candidate_id": "c-1",
                    "candidates": [
                        {"candidate_id": "c-1", "evaluation": {"verification_status": "pass", "speedup": 12.5}},
                        {"candidate_id": "c-2", "evaluation": {"verification_status": "fail", "speedup": None}},
                    ],
                },
            )
        if url.endswith("/api/v1/candidates/batches/b-fail"):
            return httpx.Response(
                200,
                json={
                    "batch_id": "b-fail",
                    "has_valid_winner": True,
                    "winner_candidate_id": "c-bad",
                    "candidates": [
                        {"candidate_id": "c-bad", "evaluation": {"verification_status": "fail", "speedup": 99.0}},
                    ],
                },
            )
        if url.endswith("/api/v1/runs/r-fail/results"):
            return httpx.Response(
                200,
                json={
                    "run": {"id": "r-fail", "status": "succeeded"},
                    "verification": {"status": "fail", "max_abs_error": 4.2},
                    "benchmark": {"speedup": 50.0},
                },
            )
        return httpx.Response(200, json={"ok": True, "url": url})

    monkeypatch.setattr(httpx, "request", fake_request)

    best_ok = mcp_server.get_best_candidate("b-pass", token="tok")
    assert best_ok.is_error is False
    assert best_ok.structured_content["has_valid_winner"] is True
    assert best_ok.structured_content["winner"]["candidate_id"] == "c-1"

    # Even if upstream mistakenly marked a failing candidate as winner, MCP gates it out
    best_bad = mcp_server.get_best_candidate("b-fail", token="tok")
    assert best_bad.is_error is False
    assert best_bad.structured_content["has_valid_winner"] is False
    assert best_bad.structured_content["winner"] is None

    ver = mcp_server.verify_candidate("r-fail", token="tok")
    assert ver.is_error is False
    assert ver.structured_content["passed"] is False

    rep = mcp_server.get_experiment_report("r-fail", token="tok")
    assert rep.is_error is False
    assert rep.structured_content["benchmark"]["speedup"] is None
