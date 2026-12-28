# Changelog

## Unreleased (`feature/mcp-production-ready`)

- Expanded MCP server from 22 to **32 registered tools** by adding `get_operator_details`, `generate_candidates`, `get_candidates`, `compare_candidates`, `request_approval`, `run_benchmark`, `verify_candidate`, `get_experiment_status`, `get_best_candidate`, and `get_experiment_report`.
- Added MCP Registry metadata (`server.json`), root `.env.example`, `SECURITY.md`, `CONTRIBUTING.md`, `docs/MCP_SETUP.md`, `docs/MCP_TOOLS.md`, `docs/DEPLOYMENT.md`, and Claude Desktop / remote HTTP client configs.
- Added VS Code extension test job to `.github/workflows/ci.yml` and strengthened `.gitignore` secret rules.

## 2026-12-28

- Bound human approval in backend (`optimizer.py`, `runs.py`, `identity.py`) to `user_id`, `experiment_id`, `candidate_sha256`, and `workload_snapshot`; blocked MCP self-approval.
- Propagated Streamable HTTP `/mcp` Bearer JWT safely via `ContextVar`.
- Released VS Code extension `v1.2.0`–`v1.2.3` (4-stage researcher sidebar, monochrome Activity Bar SVG fix, guarded MCP provider registration, automatic default project creation).
