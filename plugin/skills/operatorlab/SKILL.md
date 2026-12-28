---
name: operatorlab
description: Analyze, optimize, verify, and benchmark numerical kernels using the AGNES OperatorLab MCP server.
---

# AGNES OperatorLab MCP Workflow

Use the `operatorlab` MCP server tools to run a complete correctness-first numerical optimization workflow:

1. **`check_backend` & `list_operators`**: Verify backend health (`agnes_configured`, `status`) and inspect executable vs catalog-only operators.
2. **`create_experiment`**: Register a reproducible experiment with baseline code, operator code, matrix dimensions, density, seed, and `atol`.
3. **`analyze_code`**: Run AST static + Agnes AI bottleneck analysis (`measured: false` — hypotheses only).
4. **`suggest_optimization` / `submit_candidate`**: Generate an Agnes AI candidate or submit an edited candidate (`source_id`).
5. **`review_candidate`**: Present the diff/candidate to the user first. Only pass `decision="approved", human_confirmed=True` after explicit user approval.
6. **`run_experiment`, `get_run_status`, `get_results`, `cancel_run`**: Execute the approved candidate in the isolated sandbox and inspect verification (`max_abs_error <= atol`) and measured speedup (withheld if verification fails).
7. **`get_history`**: Browse past experiments and outcomes.
8. **`open_operatorlab_workbench`**: Open the interactive MCP App UI when supported.
