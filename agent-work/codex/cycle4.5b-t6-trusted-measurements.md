# Cycle 4.5B — T-6 Trusted Measurement Integration

## Verdict

**PASS for the integrated local backend measurement path and the tested Bubblewrap runtime.** Candidate-reported timing is no longer consumed, candidate workload mounts are read-only, parent-supervised measurements carry host-generated provenance, and results without valid provenance do not receive benchmark values or rankings.

This is not a production-readiness verdict for any remote execution provider. The reproduction and tests ran in a Linux Docker environment with Bubblewrap and the privileges required to exercise its namespaces. No production infrastructure was changed.

## Preflight

- Repository: AGNES-OPERATORLAB.
- Release branch: `release/g01-production-sync` in isolated worktree `C:\Users\Rehan\AppData\Local\Temp\agnes-g01-release`.
- Starting HEAD: `3ced7948ebc34f91d3bfd5ffb45b2ccbf01f0489`.
- The original `D:\codered` feature checkout was left untouched; this task was performed in the release worktree.
- No database migration or production configuration change was needed.

## Root cause

The previous harness collected elapsed time and memory in the candidate process and wrote a shared `metrics.json` record. Candidate code and `atexit` handlers ran in that same process and could replace those values before the host accepted them. Filesystem separation in the earlier prototype was not yet part of the authoritative operator pipeline, and persisted benchmark consumers did not require trusted measurement provenance.

## Trust boundary and design

`backend/app/engine/sandbox.py` now starts a fresh Bubblewrap worker process for each warmup and measured invocation. The trusted parent surrounds process creation and completion with `time.perf_counter_ns()` and calculates the sample itself. Timing is end-to-end isolated-worker wall latency: process launch, sandbox startup, import, one function call, NPY result serialization, and process exit. It must not be interpreted as kernel-only execution latency. Warmups are excluded.

Bubblewrap mounts the job workspace read-only at `/workspace`; `/tmp` is a private tmpfs. Candidate code has no path to a trusted metrics file because no such file exists in the worker workspace. The only result channel is inherited stdout, which is untrusted. The host accepts only one bounded numeric NPY payload with no trailing data; timing JSON or appended bytes invalidate the run. Stderr is treated as diagnostic text only. The host never imports candidate-reported timing or memory fields.

The host creates a per-worker record binding a random measurement ID, method, role, source and input hashes, sandbox evidence, requested sample count, warmups, parent-collected integer nanoseconds, result hash, and exit/timeout/failure status. Its canonical SHA-256 is checked before the runner publishes a case. The runner validates reference, baseline, and candidate worker records; an incomplete, crashed, timed-out, malformed, or invalid worker fails the case and cannot produce speedup. Persisted case records carry method, verification flag, and all three measurement-record hashes. API result/history and candidate ranking paths require this provenance before exposing times, speedup, rank, or winner status. Legacy user-code measurements without provenance are withheld; the closed built-in executor path remains allowed only where persisted environment explicitly says user source did not run.

## Adversarial reproduction

Before implementation, the original vulnerable PoC was run in the old in-process harness. It forged its own record from an honest harness mean of **0.0428398904 s** to **0.000000001 s**. The standalone fork prototype measured **0.075160256 s** and blocked that exploit. These are historical experiment figures, not directly comparable performance benchmarks.

After integration, `agent-work/codex/t6_integrated_reproduction.py` was run against the actual `sandbox.run_worker()` implementation inside the backend Linux image. Honest run (5 samples):

`0.720807489, 0.369293073, 0.571266195, 0.420405095, 0.318697026 s` (median **0.420405095 s**, host verified).

The candidate that attempted to overwrite its own and a sibling metrics file and emitted fake values to stderr produced:

`0.319993681, 0.319461971, 0.369065851, 0.319012909, 0.319234467 s` (median **0.319461971 s**, host verified). The attack marker was present in stderr, but neither metrics file existed and none of its fabricated numbers entered the accepted samples. Timing differences between these runs are cold-start/system noise; no speedup conclusion is made.

An `atexit` attempt to append JSON timing values to stdout resulted in `measurement_verified=false`, zero accepted samples, and `invalid_worker_output:ValueError`. A candidate that called `os._exit(0)` with no result produced no accepted samples. Cross-candidate overwrite left a sibling sentinel file unchanged. These behaviors are also automated in `backend/tests/test_t6_trusted_measurements.py`.

The reproduction command (from the release worktree) was:

```powershell
docker run --rm --network host --cap-add SYS_ADMIN --cap-add NET_ADMIN --security-opt seccomp=unconfined `
  --mount "type=bind,source=$PWD/backend,target=/app" `
  --mount "type=bind,source=$PWD/agent-work,target=/agent-work" `
  --workdir /app --env PYTHONPATH=/app --env SANDBOX_OS_ISOLATION=required `
  --env SANDBOX_SERVICE_ROLE=worker --env ENVIRONMENT=local `
  --entrypoint python agnes-g04-final:local /agent-work/codex/t6_integrated_reproduction.py
```

## Files changed

- `backend/app/engine/sandbox.py` — parent-owned clock/records, one process per sample, read-only workspace, bounded strict result parsing, fail-closed behavior.
- `backend/app/engine/runner.py`, `backend/app/engine/schemas/__init__.py`, `backend/app/engine/benchmarking/timer.py` — validate worker provenance and attach hashes/method to cases; no untrusted memory claims.
- `backend/app/engine/benchmarking/provenance.py` — reusable persisted provenance gate.
- `backend/app/services/runs.py`, `backend/app/services/history.py`, `backend/app/services/candidates.py` — require provenance before returning benchmark values, speedup, rank, or winner status.
- `backend/tests/test_t6_trusted_measurements.py` — integrated adversarial regression coverage.
- `backend/tests/test_phase9_bwrap_sandbox.py`, `backend/tests/test_phase10_isolation_hardening.py`, `backend/tests/test_engine.py`, `backend/tests/test_candidate_generation.py`, `backend/tests/test_phase5_reliability_security.py` — updated expectations and correctness-first provenance fixtures.
- `agent-work/codex/t6_integrated_reproduction.py` — runnable real-worker attack reproduction.

## Verification

Focused command ran in the Linux backend container with `SANDBOX_OS_ISOLATION=required`, `SANDBOX_SERVICE_ROLE=worker`:

```text
pytest -q -rA tests/test_t6_trusted_measurements.py tests/test_phase9_bwrap_sandbox.py \
  tests/test_phase10_isolation_hardening.py tests/test_engine.py \
  tests/test_candidate_generation.py tests/test_phase5_reliability_security.py
69 passed
```

This includes all six T-6 tests, all eight operator execution checks, read-only mount/network/PID/timeout checks, and ranking checks that exclude unprovenanced fast candidates.

The full backend suite ran with worker role and had one unrelated fixture/role conflict: `tests/test_candidate_api_and_jobs.py::test_mcp_http_auth_expired_and_valid_jwt` starts the API lifespan, but `tests/conftest.py` sets `RQ_ASYNC=false`; API-only lifespan startup intentionally raises unless `RQ_ASYNC=true`. The remaining suite cases completed; this is recorded as a suite limitation, not counted as T-6 passing coverage.

## Limitations and rollback

- Process startup dominates these end-to-end measurements and adds noise; performance comparisons should use the same host, runtime, and worker policy. No isolated-kernel speedup is claimed.
- A valid but incorrect candidate result can still be measured; correctness verification independently gates benchmark publication and ranking.
- Hashes provide provenance binding inside the application flow, not a signed external audit log against a privileged database administrator or compromised host.
- Bubblewrap is the tested provider here. Other operating systems/providers and deployment privilege profiles need independent integration and adversarial validation before they are declared ready.
- Roll back by reverting this task commit on the release branch. No schema migration or production setting change is involved.

## Commit

Committed in the isolated release worktree as `Integrate trusted host benchmark measurements`; see the final Git commit at the branch tip for the full hash.
