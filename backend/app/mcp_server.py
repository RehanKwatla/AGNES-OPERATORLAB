import json
import os
from pathlib import Path

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent

from app.core.catalog import OPERATORS
from app.engine.operators.registry import get_operator
from app.engine.operators.sparse_matmul import BASELINE_SOURCE as SPARSE_BASELINE
from app.engine.runner import run_operator

APP_URI = "ui://operatorlab/workbench.html"
UI_HTML_PATH = Path(__file__).with_name("mcp_ui.html")

mcp = MCPServer("AGNES OperatorLab")


def _configured_api_base() -> str:
    return (os.environ.get("OPERATORLAB_API_URL") or "http://127.0.0.1:8000").rstrip("/")


def _require_auth_headers(token: str) -> dict[str, str]:
    resolved = token or os.environ.get("OPERATORLAB_API_TOKEN", "")
    if not resolved:
        raise ValueError("Authentication token is required (pass token or set OPERATORLAB_API_TOKEN).")
    return {"Authorization": f"Bearer {resolved}"}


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
