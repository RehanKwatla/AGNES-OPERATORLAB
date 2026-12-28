import json
import os
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent

DEFAULT_API_URL = "https://agnes-operatorlab-api.onrender.com"

mcp = MCPServer("AGNES OperatorLab")


def _api_base() -> str:
    return (os.environ.get("OPERATORLAB_API_URL") or DEFAULT_API_URL).rstrip("/")


def _auth_headers(token: str = "") -> dict[str, str]:
    resolved = (token or "").strip() or os.environ.get("OPERATORLAB_API_TOKEN", "").strip()
    if not resolved:
        raise ValueError(
            "Authentication token required. Set OPERATORLAB_API_TOKEN (obtain via POST /api/v1/auth/login)."
        )
    return {"Authorization": f"Bearer {resolved}"}


def _result(payload: Any, *, is_error: bool = False) -> CallToolResult:
    structured = payload if isinstance(payload, dict) else {"result": payload}
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(structured, indent=2))],
        structuredContent=structured,
        isError=is_error,
    )


def _call(
    method: str,
    path: str,
    *,
    token: str = "",
    require_auth: bool = True,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> tuple[bool, Any]:
    headers = _auth_headers(token) if require_auth else {}
    response = httpx.request(
        method,
        f"{_api_base()}{path}",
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


@mcp.tool(title="Check backend health", description="Check connectivity and Agnes configuration on the OperatorLab backend.")
def check_backend() -> CallToolResult:
    try:
        ok, payload = _call("GET", "/api/v1/health", require_auth=False, timeout=15.0)
        return _result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="List operators", description="List supported numerical operators and whether each is executable.")
def list_operators(executable_only: bool = False) -> CallToolResult:
    try:
        ok, payload = _call("GET", "/api/v1/operators", require_auth=False, params={"limit": 100})
        if not ok or not isinstance(payload, dict):
            return _result(payload, is_error=True)
        items = [op for op in payload.get("items", []) if not executable_only or bool(op.get("executable"))]
        return _result({"operators": items})
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Get operator details", description="Return requirements and executable status for an operator code.")
def get_operator_details(operator_code: str) -> CallToolResult:
    try:
        ok, payload = _call("GET", "/api/v1/operators", require_auth=False, params={"limit": 100})
        if not ok or not isinstance(payload, dict):
            return _result(payload, is_error=True)
        matched = next((op for op in payload.get("items", []) if op.get("code") == operator_code), None)
        if matched is None:
            return _result({"error": f"Unknown operator '{operator_code}'."}, is_error=True)
        return _result(matched)
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Create experiment", description="Create a reproducible numerical experiment with baseline source code.")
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
        ok_ops, ops_payload = _call("GET", "/api/v1/operators", require_auth=False, params={"limit": 100})
        if not ok_ops or not isinstance(ops_payload, dict):
            return _result(ops_payload, is_error=True)
        matched = next(
            (op for op in ops_payload.get("items", []) if op.get("code") == operator_code or str(op.get("id")) == operator_code),
            None,
        )
        if matched is None:
            return _result({"error": f"Unknown operator '{operator_code}'."}, is_error=True)
        if not matched.get("executable"):
            return _result({"error": f"Operator '{matched.get('code')}' is catalog-only."}, is_error=True)

        pid = project_id.strip()
        if not pid:
            ok_p, p_payload = _call("GET", "/api/v1/projects", token=token, params={"limit": 20})
            if not ok_p or not isinstance(p_payload, dict):
                return _result(p_payload, is_error=True)
            items = p_payload.get("items", [])
            if items:
                pid = str(items[0]["id"])
            else:
                ok_new, new_p = _call("POST", "/api/v1/projects", token=token, json_body={"name": "MCP Experiments", "description": "Created via agnes-operatorlab-mcp"})
                if not ok_new:
                    return _result(new_p, is_error=True)
                pid = str(new_p["id"])

        ok, exp = _call(
            "POST",
            "/api/v1/experiments",
            token=token,
            json_body={
                "project_id": pid,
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
        return _result(exp, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Analyze code", description="Run AST static + Agnes AI bottleneck analysis (hypotheses, measured=false).")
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
            ok, payload = _call("POST", f"/api/v1/experiments/{experiment_id.strip()}/analysis", token=token, json_body={}, timeout=60.0)
        elif source_code.strip():
            ok, payload = _call(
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
        else:
            return _result({"error": "Provide either source_code or experiment_id."}, is_error=True)
        if ok and isinstance(payload, dict):
            payload.setdefault("measured", False)
        return _result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Suggest optimization", description="Generate an unreviewed Agnes AI optimization candidate (requires human review).")
def suggest_optimization(experiment_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _call("POST", f"/api/v1/experiments/{experiment_id}/suggestions", token=token, json_body={}, timeout=60.0)
        if ok and isinstance(payload, dict):
            payload["requires_human_review"] = True
            payload["measured"] = False
        return _result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Generate candidates", description="Trigger Nucleus Sampling (Top-p) multi-candidate generation.")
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
        ok, payload = _call(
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
        )
        return _result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Get candidates", description="Retrieve generated candidates for a batch ID.")
def get_candidates(batch_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _call("GET", f"/api/v1/candidates/batches/{batch_id}", token=token)
        return _result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Compare candidates", description="Return AST diversity, similarity pairs, and strategy classifications for a batch.")
def compare_candidates(batch_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _call("GET", f"/api/v1/candidates/batches/{batch_id}/intelligence", token=token)
        return _result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Get best candidate", description="Return the fastest verified candidate in a batch (winner=null if none passed).")
def get_best_candidate(batch_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _call("GET", f"/api/v1/candidates/batches/{batch_id}", token=token)
        if not ok or not isinstance(payload, dict):
            return _result(payload, is_error=True)
        winner_id = payload.get("winner_candidate_id") if payload.get("has_valid_winner") else None
        winner = next(
            (
                c
                for c in payload.get("candidates", [])
                if c.get("candidate_id") == winner_id
                and (c.get("evaluation") or {}).get("verification_status") == "pass"
            ),
            None,
        )
        return _result(
            {
                "batch_id": batch_id,
                "has_valid_winner": winner is not None,
                "winner": winner,
                "no_winner_reason": None if winner is not None else payload.get("no_winner_reason", "No verified passing candidate."),
            }
        )
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Submit candidate", description="Save a candidate implementation to an experiment.")
def submit_candidate(experiment_id: str, candidate_source: str, filename: str = "kernel.py", origin: str = "editor", token: str = "") -> CallToolResult:
    try:
        ok, payload = _call("POST", f"/api/v1/experiments/{experiment_id}/candidate", token=token, json_body={"filename": filename, "content": candidate_source, "origin": origin})
        return _result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Request or check human approval", description="Check out-of-band human approval status or reject a candidate. Self-approval is blocked.")
def request_approval(source_id: str, decision: str = "request_approval", note: str = "", token: str = "") -> CallToolResult:
    normalized = decision.strip().lower()
    if normalized == "rejected":
        try:
            ok, payload = _call("POST", f"/api/v1/sources/{source_id}/review", token=token, json_body={"decision": "rejected", "note": note})
            return _result(payload, is_error=not ok)
        except (httpx.HTTPError, ValueError) as exc:
            return _result({"error": str(exc)}, is_error=True)
    try:
        ok, payload = _call("GET", f"/api/v1/sources/{source_id}/review", token=token)
        if not ok or not isinstance(payload, dict):
            return _result(payload, is_error=True)
        valid = bool(payload.get("approval_valid"))
        return _result(
            {
                **payload,
                "approval_status": "approved" if valid else "awaiting_human_approval",
                "self_approval_blocked": True,
            },
            is_error=(normalized == "approved" and not valid),
        )
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Run benchmark", description="Execute an authorized experiment in the isolated sandbox.")
def run_benchmark(experiment_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _call("POST", "/api/v1/runs", token=token, json_body={"experiment_id": experiment_id}, timeout=60.0)
        return _result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Get experiment status", description="Poll lifecycle status of a run.")
def get_experiment_status(run_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _call("GET", f"/api/v1/runs/{run_id}/status", token=token)
        return _result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Verify candidate", description="Return numerical verification status, max_abs_error, oracle, and atol.")
def verify_candidate(run_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _call("GET", f"/api/v1/runs/{run_id}/results", token=token)
        if not ok or not isinstance(payload, dict):
            return _result(payload, is_error=True)
        run_info = payload.get("run") or {}
        ver = payload.get("verification") or {}
        return _result({"run_id": run_id, "passed": run_info.get("status") == "succeeded" and ver.get("status") == "pass", "verification": ver})
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Get experiment report", description="Return full correctness and performance report (speedup withheld on fail).")
def get_experiment_report(run_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _call("GET", f"/api/v1/runs/{run_id}/results", token=token)
        if ok and isinstance(payload, dict):
            run_info = payload.get("run") or {}
            ver = payload.get("verification") or {}
            bench = payload.get("benchmark")
            if not (run_info.get("status") == "succeeded" and ver.get("status") == "pass") and isinstance(bench, dict):
                bench["speedup"] = None
                bench["runtime_improvement_percent"] = None
        return _result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Cancel run", description="Cancel a queued or running experiment.")
def cancel_run(run_id: str, token: str = "") -> CallToolResult:
    try:
        ok, payload = _call("POST", f"/api/v1/runs/{run_id}/cancel", token=token)
        return _result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


@mcp.tool(title="Get history", description="List past experiments and verification outcomes.")
def get_history(project_id: str = "", limit: int = 20, offset: int = 0, token: str = "") -> CallToolResult:
    try:
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if project_id.strip():
            params["project_id"] = project_id.strip()
        ok, payload = _call("GET", "/api/v1/history", token=token, params=params)
        return _result(payload, is_error=not ok)
    except (httpx.HTTPError, ValueError) as exc:
        return _result({"error": str(exc)}, is_error=True)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
