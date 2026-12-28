import json
import os
from contextvars import ContextVar, Token
from pathlib import Path
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent

from app.core.catalog import OPERATORS
from app.engine.operators.registry import get_operator
from app.engine.operators.sparse_matmul import BASELINE_SOURCE as SPARSE_BASELINE
from app.engine.runner import run_operator

APP_URI = "ui://operatorlab/workbench.html"
UI_HTML_PATH = Path(__file__).with_name("mcp_ui.html")
_REQUEST_BEARER_TOKEN: ContextVar[str | None] = ContextVar("operatorlab_mcp_bearer_token", default=None)

mcp = MCPServer("AGNES OperatorLab")


def set_request_bearer_token(token: str) -> Token[str | None]:
    return _REQUEST_BEARER_TOKEN.set(token)


def reset_request_bearer_token(ctx_token: Token[str | None]) -> None:
    _REQUEST_BEARER_TOKEN.reset(ctx_token)


def _configured_api_base() -> str:
    return (os.environ.get("OPERATORLAB_API_URL") or "http://127.0.0.1:8000").rstrip("/")


def _require_auth_headers(token: str = "") -> dict[str, str]:
    resolved = (token or "").strip() or (_REQUEST_BEARER_TOKEN.get() or "").strip() or os.environ.get("OPERATORLAB_API_TOKEN", "").strip()
    if not resolved:
        raise ValueError(
            "Authentication token is required (configure Bearer token via HTTP header or OPERATORLAB_API_TOKEN env var)."
        )
    return {"Authorization": f"Bearer {resolved}"}


def _tool_result(payload: Any, *, is_error: bool = False) -> CallToolResult:
    structured = payload if isinstance(payload, dict) else {"result": payload}
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(structured, indent=2))],
        structuredContent=structured,
        isError=is_error,
    )


def _http_call(
    method: str,
    path: str,
    *,
    token: str = "",
    require_auth: bool = True,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    timeout: float = 15.0,
) -> tuple[bool, Any]:
    headers = _require_auth_headers(token) if require_auth else {}
    url = f"{_configured_api_base()}{path}"
    response = httpx.request(
        method,
        url,
        params=params,
        json=json_body,
        headers=headers,
        timeout=timeout,
    )
    try:
        payload = response.json()
    except ValueError:
        payload = {"error": f"Backend returned non-JSON HTTP {response.status_code}."}
    return response.is_success, payload


@mcp.tool(
    title="List OperatorLab catalog operators",
    description="List all numerical operators in the AGNES OperatorLab catalog, including executable status.",
)
def list_operators(executable_only: bool = False) -> CallToolResult:
    items = [dict(op) for op in OPERATORS if not executable_only or bool(op["executable"])]
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps({"operators": items}, indent=2))],
        structuredContent={"operators": items},
    )


@mcp.tool(
    title="Verify and benchmark a numerical kernel",
    description="Run a baseline and candidate kernel in the isolated OperatorLab subprocess sandbox, verify numerical accuracy, and measure runtime/memory.",
)
def verify_and_benchmark_kernel(
    operator: str = "sparse-gemm",
    candidate_source: str = "def sparse_gemm(A, B):\n    return A @ B\n",
    baseline_source: str = "",
    rows: int = 32,
    cols: int = 32,
    inner: int = 32,
    density: float = 0.25,
    seed: int = 1,
    dtype: str = "float64",
    atol: float = 1e-6,
    samples: int = 3,
    warmup: int = 1,
) -> CallToolResult:
    executable_codes = {str(op["code"]) for op in OPERATORS if bool(op["executable"])}
    if operator not in executable_codes:
        payload = {
            "execution_status": "rejected",
            "verification_status": "not_run",
            "rejection_reason": f"Operator '{operator}' is catalog-only. Executable operators: {', '.join(sorted(executable_codes))}.",
        }
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=True,
        )
    resolved_baseline = baseline_source.strip() or get_operator(operator).baseline_source
    report = run_operator(
        operator,
        rows=rows,
        cols=cols,
        inner=inner,
        density=density,
        seed=seed,
        dtype=dtype,
        atol=atol,
        rtol=0.0,
        baseline_source=resolved_baseline,
        candidate_source=candidate_source,
        warmup=warmup,
        samples=samples,
        timeout_seconds=60.0,
        include_suite=False,
    )
    verified = report.verification_status == "pass" and report.execution_status == "succeeded"
    payload = {
        "run_id": report.run_id,
        "operator": operator,
        "execution_status": report.execution_status,
        "verification_status": report.verification_status,
        "rejection_reason": report.rejection_reason,
        "max_absolute_error": report.max_absolute_error,
        "max_relative_error": report.max_relative_error,
        "baseline_median_seconds": None if report.baseline_runtime is None else report.baseline_runtime.median,
        "candidate_median_seconds": None if report.candidate_runtime is None else report.candidate_runtime.median,
        "speedup": report.speedup if verified else None,
        "runtime_improvement_percent": report.runtime_improvement_percent if verified else None,
    }
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
        structuredContent=payload,
    )


@mcp.tool(
    title="Static kernel analysis via Agnes",
    description="Run static bottleneck analysis on a kernel using the configured Agnes LLM endpoint.",
)
def analyze_kernel_static(
    operator: str = "Sparse GEMM",
    source: str = SPARSE_BASELINE,
    rows: int = 64,
    cols: int = 64,
    density: float | None = 0.1,
) -> CallToolResult:
    from app.ai.analyzer import analyze_source

    try:
        result = analyze_source(operator=operator, source=source, rows=rows, cols=cols, density=density)
        payload = result.model_dump()
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
        )
    except Exception as exc:
        payload = {"error": str(exc)}
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=True,
        )


@mcp.tool(
    title="Check OperatorLab backend health",
    description="Check connectivity, database/Agnes configuration, and worker mode on the OperatorLab backend.",
)
def check_backend() -> CallToolResult:
    try:
        ok, payload = _http_call("GET", "/api/v1/health", require_auth=False, timeout=10.0)
        return _tool_result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Create an OperatorLab experiment",
    description=(
        "Create a reproducible numerical experiment with baseline source code and workload parameters. "
        "Rejects catalog-only operators. Auto-selects or creates a default project if project_id is omitted."
    ),
)
def create_experiment(
    name: str,
    operator_code: str,
    baseline_source: str,
    rows: int = 64,
    cols: int = 64,
    inner_dim: int = 64,
    density: float | None = 0.25,
    seed: int = 1,
    atol: float = 1e-6,
    project_id: str = "",
    filename: str = "kernel.py",
    language: str = "Python",
    token: str = "",
) -> CallToolResult:
    try:
        ok_ops, ops_payload = _http_call("GET", "/api/v1/operators", require_auth=False, params={"limit": 100})
        if not ok_ops:
            return _tool_result(ops_payload, is_error=True)
        ops = ops_payload.get("items", []) if isinstance(ops_payload, dict) else []
        matched = next(
            (op for op in ops if op.get("code") == operator_code or str(op.get("id")) == operator_code),
            None,
        )
        if matched is None:
            return _tool_result({"error": f"Unknown operator '{operator_code}'."}, is_error=True)
        if not matched.get("executable"):
            return _tool_result(
                {
                    "error": (
                        f"Operator '{matched.get('code')}' is catalog-only and cannot be executed in the numerical sandbox."
                    )
                },
                is_error=True,
            )

        resolved_project_id = project_id.strip()
        if not resolved_project_id:
            ok_proj, proj_payload = _http_call("GET", "/api/v1/projects", token=token, params={"limit": 20})
            if not ok_proj:
                return _tool_result(proj_payload, is_error=True)
            items = proj_payload.get("items", []) if isinstance(proj_payload, dict) else []
            if items:
                resolved_project_id = str(items[0]["id"])
            else:
                ok_new, new_proj = _http_call(
                    "POST",
                    "/api/v1/projects",
                    token=token,
                    json_body={"name": "MCP Experiments", "description": "Created via AGNES OperatorLab MCP"},
                )
                if not ok_new:
                    return _tool_result(new_proj, is_error=True)
                resolved_project_id = str(new_proj["id"])

        ok_exp, exp_payload = _http_call(
            "POST",
            "/api/v1/experiments",
            token=token,
            json_body={
                "project_id": resolved_project_id,
                "operator_id": matched["id"],
                "name": name,
                "language": language,
                "rows": rows,
                "cols": cols,
                "inner_dim": inner_dim,
                "density": density,
                "seed": seed,
                "atol": atol,
                "source": {"filename": filename, "content": baseline_source, "origin": "editor"},
            },
        )
        return _tool_result(exp_payload, is_error=not ok_exp)
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Analyze numerical kernel code",
    description=(
        "Run AST-based static and optional Agnes AI bottleneck analysis on numerical source code or an existing experiment. "
        "Predictions are hypotheses (measured=false), not benchmark measurements."
    ),
)
def analyze_code(
    source_code: str = "",
    experiment_id: str = "",
    operator_hint: str = "",
    rows: int | None = None,
    cols: int | None = None,
    inner_dim: int | None = None,
    density: float | None = None,
    use_ai: bool = True,
    token: str = "",
) -> CallToolResult:
    try:
        if experiment_id.strip() and not source_code.strip():
            ok, payload = _http_call(
                "POST",
                f"/api/v1/experiments/{experiment_id.strip()}/analysis",
                token=token,
                json_body={},
                timeout=60.0,
            )
            if ok and isinstance(payload, dict):
                payload.setdefault("measured", False)
            return _tool_result(payload, is_error=not ok)

        if not source_code.strip():
            return _tool_result({"error": "Provide either source_code or experiment_id."}, is_error=True)

        ok, payload = _http_call(
            "POST",
            "/api/v1/analysis/code",
            token=token,
            json_body={
                "source_code": source_code,
                "operator_hint": operator_hint or None,
                "rows": rows,
                "cols": cols,
                "inner_dim": inner_dim,
                "density": density,
                "use_ai": use_ai,
            },
            timeout=60.0,
        )
        if ok and isinstance(payload, dict):
            payload.setdefault("measured", False)
        return _tool_result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Suggest an Agnes AI optimization candidate",
    description=(
        "Generate an Agnes AI optimization candidate for an experiment. "
        "The returned candidate is unreviewed and MUST be confirmed by a human via review_candidate before running."
    ),
)
def suggest_optimization(experiment_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _http_call(
            "POST",
            f"/api/v1/experiments/{experiment_id}/suggestions",
            token=token,
            json_body={},
            timeout=60.0,
        )
        if ok and isinstance(payload, dict):
            payload["requires_human_review"] = True
            payload["measured"] = False
        return _tool_result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Submit a candidate kernel implementation",
    description="Save a candidate kernel implementation to an experiment for review and verification.",
)
def submit_candidate(
    experiment_id: str,
    candidate_source: str,
    filename: str = "kernel.py",
    origin: str = "editor",
    token: str = "",
) -> CallToolResult:
    try:
        ok, payload = _http_call(
            "POST",
            f"/api/v1/experiments/{experiment_id}/candidate",
            token=token,
            json_body={"filename": filename, "content": candidate_source, "origin": origin},
        )
        return _tool_result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Request or check human candidate review",
    description=(
        "Check out-of-band human approval status ('status' or 'request_approval') or reject ('rejected') a candidate source_id. "
        "MCP agents CANNOT manufacture human approval: the authenticated user must approve the candidate in the "
        "OperatorLab Web UI or VS Code extension before decision='approved' / status reports approval_valid=True."
    ),
)
def review_candidate(
    source_id: str,
    decision: str = "status",
    human_confirmed: bool = False,
    note: str = "",
    token: str = "",
) -> CallToolResult:
    normalized = decision.strip().lower()
    if normalized not in ("status", "request_approval", "approved", "rejected"):
        return _tool_result(
            {"error": "decision must be 'status', 'request_approval', 'approved', or 'rejected'."},
            is_error=True,
        )
    if normalized == "rejected":
        try:
            ok, payload = _http_call(
                "POST",
                f"/api/v1/sources/{source_id}/review",
                token=token,
                json_body={"decision": "rejected", "note": note},
            )
            return _tool_result(payload, is_error=not ok)
        except (httpx.HTTPError, ValueError) as exc:
            return _tool_result({"error": str(exc)}, is_error=True)

    # For 'status', 'request_approval', or 'approved': always query real out-of-band human approval state.
    # Never allow an MCP agent to self-approve via POST /sources/{id}/review.
    try:
        ok, payload = _http_call("GET", f"/api/v1/sources/{source_id}/review", token=token)
        if not ok:
            return _tool_result(payload, is_error=True)
        approval_valid = bool(isinstance(payload, dict) and payload.get("approval_valid"))
        exp_id = payload.get("experiment_id") if isinstance(payload, dict) else None
        sha = payload.get("candidate_sha256") if isinstance(payload, dict) else None
        result_payload = {
            **(payload if isinstance(payload, dict) else {}),
            "approval_status": "approved" if approval_valid else "awaiting_human_approval",
            "self_approval_blocked": True,
            "human_action_required": None if approval_valid else (
                f"Ask the authenticated user to review and approve candidate {source_id} (sha256={sha}) "
                f"for experiment {exp_id} in the OperatorLab Web UI or VS Code extension, then call "
                f"review_candidate(source_id='{source_id}', decision='status')."
            ),
        }
        return _tool_result(result_payload, is_error=(normalized == "approved" and not approval_valid))
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Run experiment verification and benchmark",
    description="Execute the active candidate in the isolated sandbox, verify numerical accuracy against the reference oracle, and measure runtime.",
)
def run_experiment(experiment_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _http_call(
            "POST",
            "/api/v1/runs",
            token=token,
            json_body={"experiment_id": experiment_id},
            timeout=60.0,
        )
        return _tool_result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Get experiment run status",
    description="Poll the lifecycle status (queued, running, succeeded, failed) of a verification run.",
)
def get_run_status(run_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _http_call("GET", f"/api/v1/runs/{run_id}/status", token=token)
        return _tool_result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Get verification and benchmark results",
    description="Retrieve numerical verification metrics (max_abs_error, oracle, atol) and benchmark speedup (withheld if verification fails).",
)
def get_results(run_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _http_call("GET", f"/api/v1/runs/{run_id}/results", token=token)
        if ok and isinstance(payload, dict):
            run_info = payload.get("run") or {}
            ver = payload.get("verification") or {}
            bench = payload.get("benchmark")
            passed = run_info.get("status") == "succeeded" and ver.get("status") == "pass"
            if not passed and isinstance(bench, dict):
                bench["speedup"] = None
                bench["runtime_improvement_percent"] = None
        return _tool_result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Cancel an active run",
    description="Cancel a queued or running OperatorLab verification job.",
)
def cancel_run(run_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _http_call("POST", f"/api/v1/runs/{run_id}/cancel", token=token)
        return _tool_result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Get experiment history",
    description="List past OperatorLab experiments and verification/benchmark outcomes.",
)
def get_history(project_id: str = "", limit: int = 20, offset: int = 0, token: str = "") -> CallToolResult:
    try:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if project_id.strip():
            params["project_id"] = project_id.strip()
        ok, payload = _http_call("GET", "/api/v1/history", token=token, params=params)
        return _tool_result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Check OperatorLab API health",
    description="Query /api/v1/health on the configured OperatorLab backend.",
)
def api_health() -> CallToolResult:
    try:
        url = f"{_configured_api_base()}/api/v1/health"
        response = httpx.get(url, timeout=10.0)
        payload = response.json()
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=not response.is_success,
        )
    except (httpx.HTTPError, ValueError) as exc:
        payload = {"error": str(exc)}
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=True,
        )


@mcp.tool(
    title="List OperatorLab experiments via API",
    description="Fetch experiments from the configured OperatorLab API.",
)
def api_list_experiments(project_id: str = "", token: str = "") -> CallToolResult:
    try:
        headers = _require_auth_headers(token)
        params: dict[str, str | int] = {"limit": 50}
        if project_id:
            params["project_id"] = project_id
        response = httpx.get(
            f"{_configured_api_base()}/api/v1/experiments",
            params=params,
            headers=headers,
            timeout=10.0,
        )
        payload = response.json()
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=not response.is_success,
        )
    except (httpx.HTTPError, ValueError) as exc:
        payload = {"error": str(exc)}
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=True,
        )


@mcp.tool(
    title="Compare two OperatorLab runs via API",
    description="Fetch side-by-side verification and benchmark comparison for two run IDs from the configured OperatorLab API.",
)
def api_compare_runs(left_run_id: str, right_run_id: str, token: str = "") -> CallToolResult:
    try:
        headers = _require_auth_headers(token)
        response = httpx.get(
            f"{_configured_api_base()}/api/v1/benchmarks/compare",
            params={"left": left_run_id, "right": right_run_id},
            headers=headers,
            timeout=10.0,
        )
        payload = response.json()
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=not response.is_success,
        )
    except (httpx.HTTPError, ValueError) as exc:
        payload = {"error": str(exc)}
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=True,
        )


@mcp.tool(
    title="Generate Nucleus Sampling candidates via API",
    description="Trigger multi-candidate Top-p code generation and sandbox verification for a supported experiment (sparse-gemm, dot-product, or layer-normalization) on the OperatorLab backend.",
)
def api_generate_candidates(
    experiment_id: str,
    source_code: str,
    instructions: str = "",
    function_name: str = "sparse_gemm",
    top_p: float = 0.9,
    temperature: float = 0.7,
    max_tokens: int = 1024,
    token: str = "",
) -> CallToolResult:
    try:
        headers = _require_auth_headers(token)
        response = httpx.post(
            f"{_configured_api_base()}/api/v1/experiments/{experiment_id}/candidates/generate",
            json={
                "source_code": source_code,
                "function_name": function_name,
                "language": "Python",
                "instructions": instructions,
                "top_p": top_p,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "num_candidates": 5,
            },
            headers=headers,
            timeout=15.0,
        )
        payload = response.json()
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=not response.is_success,
        )
    except (httpx.HTTPError, ValueError) as exc:
        payload = {"error": str(exc)}
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=True,
        )


@mcp.tool(
    title="Get candidate generation batch status via API",
    description="Retrieve batch status, verification results, and correctness-first candidate rankings for a batch ID.",
)
def api_get_candidate_batch(batch_id: str, token: str = "") -> CallToolResult:
    try:
        headers = _require_auth_headers(token)
        response = httpx.get(
            f"{_configured_api_base()}/api/v1/candidates/batches/{batch_id}",
            headers=headers,
            timeout=10.0,
        )
        payload = response.json()
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=not response.is_success,
        )
    except (httpx.HTTPError, ValueError) as exc:
        payload = {"error": str(exc)}
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=True,
        )


@mcp.tool(
    title="Get candidate details via API",
    description="Retrieve full source code and verification/benchmark evaluation details for a generated candidate ID.",
)
def api_get_candidate_details(candidate_id: str, token: str = "") -> CallToolResult:
    try:
        headers = _require_auth_headers(token)
        response = httpx.get(
            f"{_configured_api_base()}/api/v1/candidates/{candidate_id}",
            headers=headers,
            timeout=10.0,
        )
        payload = response.json()
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=not response.is_success,
        )
    except (httpx.HTTPError, ValueError) as exc:
        payload = {"error": str(exc)}
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=True,
        )


@mcp.tool(
    title="Get candidate batch intelligence via API",
    description="Retrieve AST-verified strategy classifications, structural diversity, near-duplicates, benchmark stability, and evidence-backed candidate explanations.",
)
def api_get_batch_intelligence(batch_id: str, token: str = "") -> CallToolResult:
    try:
        headers = _require_auth_headers(token)
        response = httpx.get(
            f"{_configured_api_base()}/api/v1/candidates/batches/{batch_id}/intelligence",
            headers=headers,
            timeout=10.0,
        )
        payload = response.json()
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=not response.is_success,
        )
    except (httpx.HTTPError, ValueError) as exc:
        payload = {"error": str(exc)}
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(payload, indent=2))],
            structuredContent=payload,
            isError=True,
        )


@mcp.tool(
    title="Get operator requirements and details",
    description="Return requirements, executable status, entry point, oracle, and baseline metadata for a catalog operator.",
)
def get_operator_details(operator_code: str) -> CallToolResult:
    matched = next((dict(op) for op in OPERATORS if str(op.get("code")) == operator_code), None)
    if matched is None:
        return _tool_result({"error": f"Unknown operator '{operator_code}'."}, is_error=True)
    if bool(matched.get("executable")):
        try:
            spec = get_operator(operator_code)
            matched["entry_point"] = spec.entry_point
            matched["matrix_format"] = spec.matrix_format
            matched["max_dimension"] = 512
        except KeyError:
            pass
    return _tool_result(matched)


@mcp.tool(
    title="Generate multi-candidate optimizations via Agnes AI",
    description="Trigger Nucleus Sampling (Top-p) multi-candidate generation, AST deduplication, and verification for a supported experiment.",
)
def generate_candidates(
    experiment_id: str,
    source_code: str,
    instructions: str = "",
    function_name: str = "sparse_gemm",
    top_p: float = 0.9,
    temperature: float = 0.7,
    max_tokens: int = 1024,
    token: str = "",
) -> CallToolResult:
    try:
        ok, payload = _http_call(
            "POST",
            f"/api/v1/experiments/{experiment_id}/candidates/generate",
            token=token,
            json_body={
                "source_code": source_code,
                "function_name": function_name,
                "language": "Python",
                "instructions": instructions,
                "top_p": top_p,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "num_candidates": 5,
            },
            timeout=15.0,
        )
        return _tool_result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Get generated candidates for a batch",
    description="Retrieve generated candidate implementations, deduplication status, verification outcomes, and rankings for a batch ID.",
)
def get_candidates(batch_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _http_call("GET", f"/api/v1/candidates/batches/{batch_id}", token=token)
        return _tool_result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Compare candidates (AST diversity & similarity)",
    description="Return AST-verified strategy classifications, structural diversity, near-duplicate similarity pairs, and benchmark stability for a batch.",
)
def compare_candidates(batch_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _http_call("GET", f"/api/v1/candidates/batches/{batch_id}/intelligence", token=token)
        return _tool_result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Request human approval for a candidate",
    description=(
        "Create/check an out-of-band human approval request bound to the candidate source hash, workload, and experiment. "
        "MCP agents cannot grant themselves human approval."
    ),
)
def request_approval(source_id: str, note: str = "", token: str = "") -> CallToolResult:
    return review_candidate(source_id=source_id, decision="request_approval", note=note, token=token)


@mcp.tool(
    title="Run authorized experiment benchmark",
    description="Execute an authorized experiment in the isolated sandbox with numerical verification and median latency benchmarking.",
)
def run_benchmark(experiment_id: str, token: str = "") -> CallToolResult:
    return run_experiment(experiment_id=experiment_id, token=token)


@mcp.tool(
    title="Verify candidate numerical accuracy",
    description="Return strictly numerical verification results (status, max_abs_error, oracle, atol) for a run ID.",
)
def verify_candidate(run_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _http_call("GET", f"/api/v1/runs/{run_id}/results", token=token)
        if not ok or not isinstance(payload, dict):
            return _tool_result(payload, is_error=True)
        run_info = payload.get("run") or {}
        ver = payload.get("verification") or {}
        passed = run_info.get("status") == "succeeded" and ver.get("status") == "pass"
        return _tool_result(
            {
                "run_id": run_id,
                "run_status": run_info.get("status"),
                "passed": passed,
                "verification": ver,
            }
        )
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Get asynchronous experiment run status",
    description="Retrieve lifecycle status (queued, running, succeeded, failed) for an experiment run ID.",
)
def get_experiment_status(run_id: str, token: str = "") -> CallToolResult:
    return get_run_status(run_id=run_id, token=token)


@mcp.tool(
    title="Get best verified candidate in a batch",
    description="Return the fastest eligible verified candidate from a batch. Returns winner=null if no candidate passed numerical verification.",
)
def get_best_candidate(batch_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _http_call("GET", f"/api/v1/candidates/batches/{batch_id}", token=token)
        if not ok or not isinstance(payload, dict):
            return _tool_result(payload, is_error=True)
        winner_id = payload.get("winner_candidate_id") if payload.get("has_valid_winner") else None
        candidates = payload.get("candidates") or []
        winner = next(
            (
                c
                for c in candidates
                if c.get("candidate_id") == winner_id
                and (c.get("evaluation") or {}).get("verification_status") == "pass"
            ),
            None,
        )
        return _tool_result(
            {
                "batch_id": batch_id,
                "has_valid_winner": winner is not None,
                "winner": winner,
                "no_winner_reason": None if winner is not None else payload.get("no_winner_reason", "No verified passing candidate."),
            }
        )
    except (httpx.HTTPError, ValueError) as exc:
        return _tool_result({"error": str(exc)}, is_error=True)


@mcp.tool(
    title="Get full experiment correctness and performance report",
    description="Return complete correctness, error tolerance, memory, runtime, and environment evidence for a run ID. Speedup is withheld if verification fails.",
)
def get_experiment_report(run_id: str, token: str = "") -> CallToolResult:
    return get_results(run_id=run_id, token=token)


@mcp.tool(
    name="open_operatorlab_workbench",
    title="OperatorLab Workbench",
    description="Open the interactive OperatorLab MCP App workbench to browse operators and verify kernels in the sandbox.",
    meta={
        "ui": {"resourceUri": APP_URI},
        "com.google.antigravity/ui": {
            "entrypoints": [
                {"type": "aux_pane", "title": "OperatorLab"},
                {"type": "global", "title": "OperatorLab"},
            ]
        },
    },
)
def open_operatorlab_workbench(operator: str = "sparse-gemm") -> CallToolResult:
    operators = [dict(op) for op in OPERATORS]
    payload = {"selected_operator": operator, "operators": operators}
    return CallToolResult(
        content=[TextContent(type="text", text=f"Opened OperatorLab Workbench ({len(operators)} operators, selected={operator}).")],
        structuredContent=payload,
    )


@mcp.resource(
    APP_URI,
    name="OperatorLab Workbench UI",
    mime_type="text/html;profile=mcp-app",
    meta={"ui": {"prefersBorder": True}},
)
def workbench_ui() -> str:
    return UI_HTML_PATH.read_text(encoding="utf-8")


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
