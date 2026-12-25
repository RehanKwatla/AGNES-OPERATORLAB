# AGNES OperatorLab — Final Round Readiness Report (Updated Post-Integration)

**Audit Date:** 2026-12-25  
**Repository:** `AGNES-OPERATORLAB` (`HEAD` at `d28f0a1` + `/mcp` mount fix in `backend/app/main.py`)  
**Auditor Role:** Senior QA / Staff Backend / Frontend / Security Reviewer  

---

## 1. Executive Summary

Following the initial audit, Docker Desktop, **PostgreSQL 16** (`:5432`), **Redis 7** (`:6379`), **FastAPI** (`:8000`), **RQ Worker** (`operatorlab` queue), and **Vite** (`:5173`) were started locally to execute full-stack integration validation:

- **Full-Stack Backend & RQ (`PASS`):** `alembic upgrade head` (`0001_initial -> 0002_candidate_batches`), `python -m app.seed`, `pytest tests/test_api.py -v` (**6/6 passed**), and a live 20+ endpoint integration script against `http://127.0.0.1:8000` + live RQ worker all passed.
- **Authenticated Streamable HTTP `/mcp/` (`FIXED & PASS`):** Integration testing uncovered a `404` on `/mcp/` due to Starlette sub-mounting (`mcp.streamable_http_app()` defaulted to internal path `/mcp`, making the mounted path `/mcp/mcp`). Fixed in `backend/app/main.py` via `mcp.streamable_http_app(streamable_http_path="/")`; verified `200 OK` on `initialize` and `tools/call` (`verify_and_benchmark_kernel` → `verification_status: "pass"`).
- **VS Code Extension Live Integration (`PASS` for API client):** Compiled `AgnesApiClient` (`vscode-operatorlab/dist/apiClient.js`) executed real `login`, `listOperators` (15 total, 7 executable), `listProjects`, and `createExperiment` against `http://127.0.0.1:8000`.
- **Live Agnes AI (`BLOCKED`):** `AGNES_API_KEY` is not configured in the local environment (`agnes_configured: false`). Mocked Agnes suite (`tests/test_agnes.py`) passes **4/4**.
- **Interactive Browser E2E (`BLOCKED` for Chrome DevTools):** Vite dev server (`:5173`) and `/api` proxy to `:8000` were verified (`200 OK`), while automated Chrome click-through was `BLOCKED` because Chrome remote debugging (`DevToolsActivePort`) is not enabled and Playwright is not installed.

---

## Summary Matrix (Updated)

| Area | Status | Evidence | Critical Issues |
|---|---|---|---|
| Docker, Postgres (`:5432`), Redis (`:6379`) | `PASS` | `docker compose up -d postgres redis`, `nc -z` succeeded | None |
| Alembic Migrations & Seed | `PASS` | `alembic upgrade head` (`0001 -> 0002`), `python -m app.seed` | None |
| Backend API Test Suite (`test_api.py`) | `PASS` | `pytest tests/test_api.py -v` → **6/6 passed** in `4.70s` | None |
| Live FastAPI + RQ Worker End-to-End | `PASS` | Live HTTP calls: auth, CRUD, `409` reject guard, RQ run `229.12×`, rerun, compare, sweep, CSV, usage | None |
| Authenticated HTTP `/mcp/` | `PASS` | Fixed `streamable_http_path="/"` in `main.py`; `initialize` + `tools/call` → `200 OK` | Needs commit/push of 1-line `main.py` fix |
| MCP `stdio` Transport | `PASS` | JSON-RPC `initialize`, `tools/list` (11 tools), `tools/call` + `pytest tests/test_mcp.py` (4/4) | None |
| Numerical Engine (7 Operators) | `PASS` | 14/14 (`float64` & `float32`) + 28/28 scaling sweep (`64–512`) | `radix-4-fft` accepts arbitrary $N$ |
| Correctness Gate (`comparator.py`) | `PASS` | 10/10 gate cases passed (incl. `NaN`, `Inf`, `complex128`, shape) | None |
| VS Code Extension (`vscode-operatorlab`) | `PASS` (client/unit) | `npm test` **30/30**; live `AgnesApiClient` login + ops + project + createExperiment passed | Interactive Electron UI click-through `NOT TESTED` |
| Live Agnes AI (`apihub.agnes-ai.com`) | `BLOCKED` | `health` reports `agnes_configured: false`; `test_agnes.py` (4/4 mocked) passes | Set `AGNES_API_KEY` for live Demo C |
| Browser E2E (Chrome DevTools) | `BLOCKED` | Vite `:5173` + `/api/v1/health` proxy `200 OK`; Chrome `DevToolsActivePort` missing | Enable Chrome remote debugging or test manually in browser |
| Sandbox Security | `PARTIAL` | `python -I`, env strip, timeout, crash, macOS `deny network*` verified | Non-`.env` file reads allowed on macOS; Linux relies on container |

---

## Priority 1: Full-Stack Integration Results

Executed against live `uvicorn app.main:app` (`:8000`) + `rq worker operatorlab` + PostgreSQL 16 + Redis 7:

- `GET /api/v1/health` → `200` (`{'status': 'ok', 'agnes_configured': False, 'rq_async': True}`)
- `POST /api/v1/auth/register` → `201`; duplicate register → `409`; invalid login → `401`; `GET /api/v1/auth/me` → `200`; `PATCH /api/v1/auth/password` + re-login → `200`
- `POST /api/v1/projects` → `201`; `PATCH` archive (`archived`) → `200`; `PATCH` restore (`active`) → `200`; `DELETE` cleanup → `204`
- `POST /api/v1/experiments` → `201`; `PATCH` (`rows=64`) → `200`; `PUT /source` → `200`; `POST /candidate` → `200`
- `POST /api/v1/sources/{id}/review` (`rejected`) → `200` → `POST /api/v1/runs` → **`409 suggestion_rejected`**
- `POST /api/v1/sources/{id}/review` (`approved`) → `200` → `POST /api/v1/runs` → `201 queued` → RQ worker completed `succeeded` / `pass` (`speedup: 229.12×`)
- `POST /api/v1/runs/{id}/rerun` → `201`; `GET /api/v1/benchmarks/compare` → `200` (`pass` vs `pass`); `POST /api/v1/runs/{id}/cancel` on finished run → `409`; `GET /api/v1/experiments/{id}/runs` → `200` (`total: 2`)
- `POST /api/v1/experiments/{id}/scaling-sweep` (`[64, 128]`) → `200` (`2` points)
- `GET /api/v1/history`, `/history.csv`, `/activity`, `/usage?window=7d`, `PATCH /settings` → all `200`

---

## Priority 2: Live Agnes Integration

- **`BLOCKED`** — `AGNES_API_KEY` is unset in this environment (`health.agnes_configured == false`).
- Mocked integration (`tests/test_agnes.py`, 4/4) and rejection/approval enforcement on `/runs` (`409 suggestion_rejected` → `201 queued` after approval) are both verified.

---

## Priority 3: Browser End-to-End Testing

- **Vite + Proxy (`PASS`):** `http://127.0.0.1:5173/` serves the React app and proxies `/api/v1/health` to FastAPI `:8000` (`200 OK`).
- **Automated Chrome E2E (`BLOCKED`):** `browser` subagent could not connect to Chrome (`DevToolsActivePort` missing; Chrome remote debugging not enabled) and `playwright` is not installed.

---

## Priority 4: MCP & VS Code Live Integration

- **Authenticated Streamable HTTP `/mcp/` (`PASS` after fix):**
  - Unauthenticated `POST /mcp/` → `401 Unauthorized`.
  - Authenticated `POST /mcp/` (`initialize` → `200`, `mcp-session-id` issued; `tools/call` `verify_and_benchmark_kernel` on `sparse-gemm` `16×16` → `200` SSE response with `"execution_status": "succeeded", "verification_status": "pass", "max_absolute_error": 0.0`).
- **VS Code Extension `AgnesApiClient` (`PASS`):**
  - Executed `vscode-operatorlab/dist/apiClient.js` against `http://127.0.0.1:8000`: `login` (`true`), `listOperators` (`15`, `7` executable), `listProjects` (`2`), `createExperiment` (`201`).

---

## Priority 5: Benchmark Credibility Analysis

- **Why speedups are 170×–3,286× (`sparse-gemm` / `blocked-gemm`):**
  - The baselines in `sparse_matmul.py` and `dense_matmul.py` are **pure-Python nested loops**, while the default candidates (`A @ B`) invoke **compiled C/Fortran BLAS (`dgemm`) and SciPy C++ (`csr_matmat`)**.
  - Both baseline and candidate execute on identical `inputs.npz` data in separate `python -I` subprocesses with `warmup=1`, `samples=3`, `perf_counter`, and `tracemalloc`.
  - **Presentation guidance:** Present these speedups honestly as **naive Python loop baseline vs compiled C/BLAS/SciPy candidate**, not as a custom C/CUDA kernel outperforming BLAS.
  - **Small-vector noise:** For `dot-product` and `tree-reduction` at `n <= 512`, candidate median runtime is ~`3 µs` (`160 B` tracemalloc), where Python call overhead dominates; larger `n` or more samples reduces variance.

---

## Priority 6: Remaining Technical Issues

1. **Bug fixed during validation:** `backend/app/main.py` updated to `mcp.streamable_http_app(streamable_http_path="/")` (fixes `404` on `/mcp/`). *Needs commit & push.*
2. **`radix-4-fft` naming vs input size:** Supports arbitrary $N$ via $O(N^2)$ DFT baseline and `numpy.fft.fft` oracle without enforcing $N = 4^k$. Safe to document before the event; strict $4^k$ check is optional later.
3. **Python linting/typechecking:** `ruff` and `mypy` are not installed in `backend/.venv`. Safe to add after the event.
4. **Sandbox filesystem isolation:** Candidate code can read non-`.env` host files on macOS; Linux `process-guard+rlimit` relies on Docker containerization for FS/network isolation (longer-term architectural hardening).

---

## Final Round Readiness Verdict

**OVERALL VERDICT: READY WITH RISKS**

- **Ready to demonstrate right now (locally):**
  - Full Dockerized Postgres + Redis + FastAPI + RQ worker + Vite stack (`:5173` / `:8000`).
  - Demo A (verified pass), Demo B (verified fail + `speedup: null`), Demo D (7-operator `64–512` scaling sweep), Demo E (MCP `stdio`, authenticated HTTP `/mcp/`, and VS Code extension).
- **Remaining attention before final round:**
  1. Commit and push the 1-line `/mcp` fix in `backend/app/main.py`.
  2. Set `AGNES_API_KEY` on the demo machine (or Render) to run **Demo C (live Agnes AI)** end-to-end.
  3. Do one quick manual click-through in your browser at `http://127.0.0.1:5173/` (since automated Chrome DevTools was unavailable).
