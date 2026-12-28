# AGNES OperatorLab — MCP Tools Reference (32 Registered Tools)

All tools are implemented in [`backend/app/mcp_server.py`](../backend/app/mcp_server.py) and delegate to existing FastAPI endpoints, Agnes AI services, and the isolated numerical runner.

## Core Workflow Tools

| Tool | Purpose | Auth | Key Invariants |
|---|---|---|---|
| `list_operators` | List all catalog operators (`executable_only` filter). | No | Distinguishes executable vs catalog-only. |
| `get_operator_details` | Return entry point, oracle, matrix format, and dimension limit. | No | Rejects unknown operator codes. |
| `check_backend` | Check `/api/v1/health` (`status`, `agnes_configured`, `rq_async`). | No | Actionable error on disconnect. |
| `create_experiment` | Create reproducible experiment + baseline source. | JWT | Rejects catalog-only operators. |
| `analyze_code` | AST static + optional Agnes AI bottleneck analysis. | JWT | Always returns `measured: false`. |
| `suggest_optimization` | Generate an unreviewed Agnes AI optimization candidate. | JWT | Sets `requires_human_review: true`. |
| `submit_candidate` | Save candidate source artifact to an experiment. | JWT | Supersedes prior candidate. |
| `generate_candidates` | Trigger Nucleus Sampling (`Top-p`) 5-candidate batch. | JWT | Supported operators only. |
| `get_candidates` | Retrieve generated candidates and rankings for a batch. | JWT | Backend enforces verification gate. |
| `compare_candidates` | AST diversity, strategy coverage, similarity & stability report. | JWT | Evidence-based AST signals. |
| `request_approval` | Check/request out-of-band human approval status. | JWT | Cannot self-approve. |
| `review_candidate` | Reject a candidate or poll bound out-of-band human approval. | JWT | Self-approval blocked (`self_approval_blocked: true`). |
| `run_experiment` / `run_benchmark` | Trigger isolated execution + verification + benchmarking. | JWT | Blocked if rejected or approval stale. |
| `get_run_status` / `get_experiment_status` | Poll run lifecycle (`queued`, `running`, `succeeded`, `failed`). | JWT | Ownership enforced. |
| `verify_candidate` | Return strictly verification metrics (`passed`, `max_abs_error`, `atol`). | JWT | Oracle comparison only (not formal proof). |
| `get_results` / `get_experiment_report` | Return full correctness + performance evidence. | JWT | Forces `speedup = null` on failure. |
| `get_best_candidate` | Return fastest eligible verified candidate in a batch. | JWT | Returns `winner: null` unless `verification_status == "pass"`. |
| `cancel_run` | Cancel queued/running verification job. | JWT | Ownership enforced. |
| `get_history` | List past experiments and verification outcomes. | JWT | Scoped to authenticated user. |

## Additional / Legacy Compatible Tools

- `verify_and_benchmark_kernel` — Direct local sandbox verification/benchmark call.
- `analyze_kernel_static` — Direct local static/Agnes analysis helper.
- `api_health`, `api_list_experiments`, `api_compare_runs` — Read-only API helpers.
- `api_generate_candidates`, `api_get_candidate_batch`, `api_get_candidate_details`, `api_get_batch_intelligence` — Nucleus Sampling batch helpers.
- `open_operatorlab_workbench` — Opens the `ui://operatorlab/workbench.html` MCP App resource.
