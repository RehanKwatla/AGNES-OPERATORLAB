# AGNES OperatorLab — Linux Integration Validation Report

**Date**: 2026-12-22  
**Branch**: `main` (base commit `03d72e6` + test fixes from this validation pass)  
**Environment**: WSL2 Ubuntu 26.04 LTS (`resolute`)

---

## A. Environment

| Component | Version / Status |
|---|---|
| OS | Ubuntu 26.04 LTS (WSL2) |
| Python | `3.14.4` (`/root/operatorlab-venv`, installed from `backend/requirements.txt`) |
| `mcp` SDK | `2.4.0` (`>=2.4.0` satisfied) |
| `pytest` | `9.2.0` |
| PostgreSQL | `18.7` (`postgresql.service` active; disposable databases `operatorlab` and `operatorlab_test` created for role `operatorlab`) |
| Redis | `8.0.5` (`redis-server.service` active; `redis-cli ping` → `PONG`) |
| `backend/.env` / `AGNES_API_KEY` | Not present — no live provider credentials configured |

*Note*: The virtual environment was created at `/root/operatorlab-venv` inside WSL2 (instead of `/mnt/d/codered/backend/.venv`) to avoid NTFS/9P installation overhead and symlink issues. No existing `.env` files or host databases were modified.

---

## B. Migration Results

Executed against disposable PostgreSQL 18.7 database `operatorlab_test`:

1. **`alembic upgrade head`**: **PASS** (`"" → 0001_initial → 0002_candidate_batches (head)`).
2. **`alembic downgrade 0001_initial`**: **PASS** (dropped `candidate_evaluations`, `candidate_artifacts`, `candidate_batches`; remaining tables matched `0001_initial`).
3. **`alembic upgrade head` (re-upgrade)**: **PASS** (`0001_initial → 0002_candidate_batches (head)`).

### Verified PostgreSQL Schema (`inspect(engine)`)
- **`candidate_batches`**:
  - FKs: `experiment_id → experiments (CASCADE)`, `parent_source_id → source_artifacts (SET NULL)`, `requested_by_user_id → users (CASCADE)`
  - Indexes: `ix_candidate_batches_experiment_id`, `ix_candidate_batches_requested_by_user_id`, `ix_candidate_batches_status`
  - Check constraint: `status IN ('queued', 'generating', 'verifying', 'succeeded', 'partial', 'failed')`
- **`candidate_artifacts`**:
  - FKs: `batch_id → candidate_batches (CASCADE)`, `experiment_id → experiments (CASCADE)`
  - Indexes: `ix_candidate_artifacts_batch_id`, `ix_candidate_artifacts_experiment_id`
  - Check constraints: `generation_status IN ('succeeded', 'failed')`, `validation_status IN ('valid', 'invalid_syntax', 'invalid_signature', 'empty', 'malformed', 'not_validated')`
- **`candidate_evaluations`**:
  - FKs: `batch_id → candidate_batches (CASCADE)`, `candidate_id → candidate_artifacts (CASCADE)`
  - Indexes: `ix_candidate_evaluations_batch_id`, `uq_candidate_evaluations_candidate_id`
  - Unique constraint: `uq_candidate_evaluations_candidate_id (candidate_id)`
  - Check constraints: `execution_status IN ('succeeded', 'failed', 'rejected', 'skipped')`, `verification_status IN ('pass', 'fail', 'error', 'not_run')`

---

## C. Test Results

Command: `/root/operatorlab-venv/bin/pytest -v` (inside `/mnt/d/codered/backend`):

| Test Suite | Passed | Failed | Skipped | Status |
|---|---:|---:|---:|---|
| `tests/test_agnes.py` | 6 | 0 | 0 | **PASS** |
| `tests/test_api.py` | 6 | 0 | 0 | **PASS** |
| `tests/test_candidate_api_and_jobs.py` | 5 | 0 | 0 | **PASS** |
| `tests/test_candidate_generation.py` | 6 | 0 | 0 | **PASS** |
| `tests/test_engine.py` | 17 | 0 | 0 | **PASS** |
| `tests/test_mcp.py` | 4 | 0 | 0 | **PASS** |
| **Total** | **44** | **0** | **0** | **PASS** (`62.02s`, 1 Alembic deprecation warning) |

---

## D. Nucleus Sampling Results

- **Provider mode tested**: **Mocked** (`httpx.MockTransport` / mocked `httpx.Client.post`). **Live Agnes API provider test was NOT executed** because `AGNES_API_KEY` is not configured.
- **Sampling parameters verified**: `num_candidates = 5`, `top_p = 0.9`, `temperature = 0.7`, `max_tokens = 1024`.
- **Provider `n=5` & fallback**: Verified single-call `n=5` handling, unsupported-`n` `400` triggering exactly 1 probe (`calls["probe"] == 1`) followed by 5 controlled fallback requests (`calls["fallback"] == 5`), and partial-failure accounting without fabricating candidates.
- **Validation & deduplication**: Verified `ast.parse()` syntax checking, exact 2-arg `sparse_gemm(A, B)` signature enforcement, raw + AST-normalized SHA-256 deduplication (`is_duplicate=True`, `duplicate_of_candidate_id` retained), and `AppError` code preservation in `execute_candidate_batch()`.

---

## E. End-to-End Results

Verified in `test_e2e_sparse_gemm_batch_persistence_sandbox_verification_and_ranking` against **real PostgreSQL 18.7** and the **real Linux subprocess sandbox** (`rq_async=False`, mocked Agnes response):
- API accepted `POST /api/v1/experiments/{id}/candidates/generate` (`202 Accepted`).
- Persisted `CandidateBatch`, 5 `CandidateArtifact` rows, and 5 `CandidateEvaluation` rows.
- Deduplicated 1 AST-equivalent duplicate (`is_duplicate=True`, `rank=None`, `speedup=None`).
- Rejected 1 syntax-error candidate (`validation_status="invalid_syntax"`, `rank=None`, `speedup=None`).
- Failed numerical verification on `(A @ B) * 0.0` (`verification_status="fail"`, `rank=None`, `speedup=None`).
- Verified and benchmarked 2 passing candidates (`A @ B` and `A.dot(B)`), assigning `rank` `1` and `2` and setting `winner_candidate_id`.
- Retrieved full batch via `GET /api/v1/candidates/batches/{batch_id}` and winner source/cases via `GET /api/v1/candidates/{candidate_id}`.
- Verified Redis-backed `enqueue_candidate_batch` mock path + `409 batch_in_progress` duplicate active batch guard. *(A live standalone `rq worker` daemon process was not started during this test run.)*

---

## F. Security Results

- **MCP Streamable HTTP authentication (`/mcp`)**:
  - Missing JWT → `401` (**verified**).
  - Invalid JWT → `401` (**verified**).
  - Expired JWT → `401` (**verified**).
  - Valid JWT for existing user → accepted past `_MCPAuthMiddleware` (`status_code != 401`, **verified**).
- **SSRF protection (legacy & new MCP tools)**:
  - `api_health`, `api_list_experiments`, `api_compare_runs` no longer accept `api_url` (**verified** in `test_mcp.py`).
  - `api_generate_candidates`, `api_get_candidate_batch`, `api_get_candidate_details` send `Authorization` strictly to `OPERATORLAB_API_URL` and handle missing token, `401`, timeout, invalid JSON, and `500` cleanly (**verified** in `test_mcp.py`).
- **Rate limiting**: Redis-backed `_limit_candidate_generation` enforced `10` requests per user per `600s`; 11th request returned `429 rate_limited` (**verified** against live Redis 8.0.5).
- **Experiment ownership**: Non-owner batch access returned `404` (**verified**).
- **Remaining sandbox risk**: `backend/app/engine/sandbox.py` uses Python-level `open`/`socket` monkeypatching on Linux (`process-guard+rlimit`) rather than OS-level container/seccomp isolation, and has no `lock_worker()` isolation on Windows. Do **not** expose untrusted execution publicly.

---

## G. Bugs Fixed

1. **`backend/tests/test_api.py`** (`test_experiment_and_real_run`): Line 73 tested `blocked-gemm` expecting `422 not_executable`, but `blocked-gemm` is marked `executable: True` in `catalog.py`. Updated to test catalog-only `batched-gemm`.
2. **`backend/tests/test_candidate_api_and_jobs.py`** (`test_candidate_batch_flow_and_duplicate_guard`): Removed disallowed `workspace_name` field from `RegisterRequest` JSON payloads (`extra="forbid"` in `app/schemas/auth.py`). Also added E2E sandbox/DB, expired/valid JWT `/mcp`, and Redis rate-limit tests.

---

## H. Remaining Issues

| Priority | Issue | Status |
|---|---|---|
| **P0** | Live Agnes API compatibility test (`n=5`, `top_p=0.9`, `temperature=0.7`, `max_tokens=1024`) | Not verified (requires `AGNES_API_KEY` + user authorization) |
| **P1** | OS-level container/seccomp sandbox isolation before public deployment | Open (`sandbox.py` uses Python monkeypatching on Linux) |
| **P2** | Live standalone `rq worker operatorlab` execution of `execute_candidate_batch` | Not verified (API/DB/queue enqueue tested; worker daemon not started) |
| **P2** | Batch cancellation endpoint with real subprocess termination | Deferred (requires RQ `send_stop_job_command` + cooperative cancel check) |
| **P3** | `Alembic` `DeprecationWarning` about missing `path_separator` in `alembic.ini` | Minor warning |

---

## I. Final Verdict

- **Verdict**: **PARTIAL PASS**
- **Rationale**: All 44 backend tests pass on real Linux (WSL2 Ubuntu 26.04 LTS, Python 3.14.4, PostgreSQL 18.7, Redis 8.0.5, `mcp==2.4.0`), Alembic `upgrade → downgrade → upgrade` and schema inspection succeed cleanly, `/mcp` JWT auth, legacy SSRF removal, Redis rate limiting, and the full end-to-end Sparse GEMM batch pipeline (with real sandbox verification and correctness-first ranking) all passed. It is **PARTIAL PASS** rather than **PASS** strictly because live Agnes API compatibility (`AGNES_API_KEY` not configured) and a standalone live `rq worker` daemon run were not executed, and `sandbox.py` remains Python-level rather than OS-container isolation.
