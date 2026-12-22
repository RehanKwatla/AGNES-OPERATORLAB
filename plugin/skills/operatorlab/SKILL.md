---
name: operatorlab
description: Verify, benchmark, and analyze numerical kernels using the AGNES OperatorLab MCP server.
---

# AGNES OperatorLab Extension

Use the `operatorlab` MCP server tools to inspect the operator catalog, verify candidate kernels in an isolated subprocess sandbox, and compare benchmark runs:

1. **`list_operators`**: Check which operators are executable (`sparse-gemm`, `blocked-gemm`) vs catalog-only.
2. **`verify_and_benchmark_kernel`**: Run a baseline and candidate kernel in the isolated sandbox. Speedup is only reported when `verification_status == "pass"` (`abs_error <= atol`).
3. **`analyze_kernel_static`**: Run static bottleneck analysis via Agnes when `AGNES_API_KEY` is configured on the server.
4. **`open_operatorlab_workbench`**: Open the interactive MCP App workbench in the side pane or sidebar.
5. **`api_health` / `api_list_experiments` / `api_compare_runs`**: Inspect experiments and compare runs on a running OperatorLab backend (`OPERATORLAB_API_URL`).
