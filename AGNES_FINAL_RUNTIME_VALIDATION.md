# AGNES OperatorLab — Final Runtime Validation Report

**Date**: 2026-12-22  
**Branch**: `main` (commit `2d03743`)  
**Environment**: WSL2 Ubuntu 26.04 LTS (`Python 3.14.4`, `PostgreSQL 18.7`, `Redis 8.0.5`, `rq 3.0.1`, `mcp 2.4.0`)

---

## 1. Standalone RQ Worker Validation (Task 1) — **PASS**

Executed against disposable database `operatorlab_test` and live Redis `localhost:6379/0` with `RQ_ASYNC=true` and `AGNES_API_KEY=""`.

- **Worker started**: `rq worker operatorlab --url redis://localhost:6379/0` (`PID 539`, worker ID `27fc19d8f759420999e5edd2357ca3f3`, RQ `3.0.1`).
- **API submission**: `POST /api/v1/experiments/96280896-a44b-4131-8a1d-fe1dd102c4d4/candidates/generate` returned `202 Accepted`:
  - `batch_id`: `c27d4cbc-023a-4ff6-94ee-e08b808059dc`
  - `initial_status`: `queued`
  - `rq_job_id`: `4e736d69-e82f-48f5-a023-130de97a00e3`
- **Standalone worker execution log**:
  ```text
  17:12:03 Worker 27fc19d8f759420999e5edd2357ca3f3: started with PID 539, version 3.0.1
  17:12:03 *** Listening on operatorlab...
  17:12:09 Worker 27fc19d8f759420999e5edd2357ca3f3: operatorlab: app.workers.jobs.execute_candidate_batch('c27d4cbc-023a-4ff6-94ee-e08b808059dc') (4e736d69-e82f-48f5-a023-130de97a00e3)
  17:12:11 Successfully completed app.workers.jobs.execute_candidate_batch('c27d4cbc-023a-4ff6-94ee-e08b808059dc') job in 0:00:01.947570s on worker 27fc19d8f759420999e5edd2357ca3f3
  17:12:11 Worker 27fc19d8f759420999e5edd2357ca3f3: operatorlab: Job OK (4e736d69-e82f-48f5-a023-130de97a00e3)
  17:12:12 Worker 27fc19d8f759420999e5edd2357ca3f3 [PID 539]: warm shut down requested
  ```
- **API retrieval & status transition**: Polled `GET /api/v1/candidates/batches/c27d4cbc-023a-4ff6-94ee-e08b808059dc`:
  - Transitioned from `queued` → `failed` on poll 4 (`started_at: 2026-12-22T17:12:11.400116Z`, `finished_at: 2026-12-22T17:12:11.406873Z`).
  - Preserved exact error code across the RQ worker boundary: `error_code: "agnes_unconfigured"`, `error_message: "AGNES_API_KEY is not configured on the server."`.
- **Result**: Redis enqueue, standalone RQ worker pickup, DB persistence, error-code preservation, and API retrieval all **verified end-to-end**.

---

## 2. Live Agnes Provider Smoke Test (Task 2) — **BLOCKED**

- Checked `backend/.env`: `AGNES_ENV_KEY=missing` (`backend/.env` does not exist and no `AGNES_API_KEY` is configured).
- **Status**: **BLOCKED** — No external API call was made and no live provider results are claimed or fabricated.
- Mocked provider behavior (`n=5`, `top_p=0.9`, `temperature=0.7`, `max_tokens=1024`, unsupported-`n` fallback, partial failures) remains verified in `tests/test_agnes.py` and `tests/test_candidate_generation.py`.

---

## 3. Sandbox Security Assessment (Task 3)

Inspected `backend/app/engine/sandbox.py` (no rewrite performed).

- **Existing restrictions**:
  - Separate isolated Python interpreter (`sys.executable -I`), stripped child env (`_child_env` omits `AGNES_API_KEY`, `DATABASE_URL`, `JWT_SECRET`, `REDIS_URL`).
  - Output/error secret redaction (`_sanitize` replaces `SECRET_ENV_NAMES` values).
  - POSIX `rlimit` caps (`RLIMIT_AS`, `RLIMIT_CPU`, `RLIMIT_FSIZE`) and `SIGKILL` process-group termination on timeout.
  - macOS: `sandbox-exec` with `(allow default)`, `(deny network*)`, and explicit denies for `.env` / `backend/.env`.
  - Linux: `lock_worker()` monkeypatches Python `io.open`, `builtins.open`, `os.open` (blocking `.env` / `.env.*` basenames) and `socket.socket.connect` / `connect_ex`.
- **Python-level monkeypatch limitations**: Bypassable via `ctypes`, native C extensions, `subprocess`, `os.system`, or `os.exec*`. Does **not** provide a true OS security boundary.
- **Windows vs. Linux differences**:
  - Windows cannot import POSIX `resource` (`sandbox.py:3`), so `runner.py` / `sandbox.py` do not run on native Windows; `lock_worker()` is a no-op outside Linux (`if sys.platform != "linux": return`).
  - Linux has `process-guard+rlimit` (monkeypatch + POSIX rlimits); macOS has `sandbox-exec-deny-network+rlimit`.
- **Network & filesystem risks**: On Linux, raw syscalls or spawned subprocesses can bypass Python socket/open hooks to open network connections or read non-`.env` files accessible to the worker UID.
- **Process isolation limitations**: Candidate code runs as the same OS user inside the same PID/mount/network namespace as the worker process.
- **Recommended OS-level isolation**: Run untrusted candidate execution inside an ephemeral unprivileged container or microVM (Docker with `--network=none --read-only --cap-drop=ALL --pids-limit`, `nsjail`, `bubblewrap`, or gVisor/Firecracker) with strict cgroup CPU/memory limits and seccomp filtering.

**The current sandbox is NOT production-safe for untrusted public code execution.**

---

## 4. Final Regression Test Results (Task 4) — **PASS**

Command: `/root/operatorlab-venv/bin/pytest -v` (WSL2 Ubuntu 26.04 LTS, `/mnt/d/codered/backend`):

- **44 passed, 0 failed, 0 skipped, 1 warning in 53.69s**
  - `tests/test_agnes.py`: 6/6 passed
  - `tests/test_api.py`: 6/6 passed
  - `tests/test_candidate_api_and_jobs.py`: 5/5 passed
  - `tests/test_candidate_generation.py`: 6/6 passed
  - `tests/test_engine.py`: 17/17 passed
  - `tests/test_mcp.py`: 4/4 passed
- No regressions introduced.

---

## 5. Remaining Blockers

1. **Live Agnes API smoke test (External)**: Requires `AGNES_API_KEY` and explicit authorization to run 1 controlled batch (`n=5`, `top_p=0.9`, `temperature=0.7`, `max_tokens=1024`) to confirm real provider `n=5` support, response structure, and token usage.
2. **OS-level sandbox hardening (Security)**: Required before exposing candidate execution to untrusted/public users.

---

## 6. Final Recommendation & Verdict

- **Verdict**: **PARTIAL PASS**
- **Rationale**: Every local Linux runtime component is now verified end-to-end—including PostgreSQL migrations, Redis enqueue, **real standalone RQ worker execution**, error-code preservation (`agnes_unconfigured`), `/mcp` JWT auth, SSRF removal, Redis rate limiting, sandbox verification/correctness-first ranking, and 44/44 passing tests. It remains **PARTIAL PASS** strictly because the live Agnes provider smoke test is **BLOCKED** (missing `AGNES_API_KEY`) and the Linux sandbox remains Python-level rather than OS-container isolation.
- **Next step**: Provide a test `AGNES_API_KEY` to execute the single live smoke test, and containerize `sandbox.py` workers before any public/multi-tenant deployment.
