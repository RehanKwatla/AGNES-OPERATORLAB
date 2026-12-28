# P1 G-04 — Sandbox startup verification

## Preflight and baseline

- User checkout: `D:\codered`, branch `feature/nucleus-sampling-expansion`, HEAD `0551e64e98985ecfc4d265bd79113723f82f6940`, dirty with unrelated user/agent files. It does not contain D-1/D-2 `3ced7948ebc34f91d3bfd5ffb45b2ccbf01f0489` or Cycle 4.6 `33dcc408bc947114605c339fa6c5169643211d47`.
- Remediation worktree: `C:\Users\Rehan\AppData\Local\Temp\agnes-p1-backend`, branch `p1-backend-correctness`, based on `33dcc40`. D-1/D-2 is an ancestor and T-6 `8fb17f359240c81d64e0553bb4bd254faee7bdb2` is an ancestor. Original checkout was not edited.
- Before P1 edits, the 66 focused startup, runner, sandbox, D-1/D-2, Cycle 4.6, and T-6 tests on the correct base passed. A full suite on the user feature checkout was also run and had multiple failures, including real runner/API execution failures; that checkout lacked the later worker boundary. It was not used as the implementation base.

## Root cause and implementation

Startup wiring was already present on the authoritative Cycle 4.6 base: API lifespan calls `verify_sandbox_startup`, `app.workers.start.main()` gates worker startup, and `run_worker` reaches `_command` before execution. Candidate execution also had a per-workload D-1 probe. The inefficiency was that startup and candidate launch ran redundant generic probes before their effective probe. The candidate launch path now checks only policy/role preliminaries and requires its exact workload probe; it no longer accepts a configuration-only probe as execution proof. Startup performs one profile probe, and the worker-specific startup path remains fail-closed.

API-only startup requires `RQ_ASYNC=true` and reports execution as delegated. API-only code cannot execute locally. A worker must pass its own startup gate. Combined mode verifies the local boundary, and each job still verifies exact argv, environment, profile and resource limits.

## Files changed

- `backend/app/engine/sandbox.py`: startup role handling, one startup probe, exact per-workload execution gate, and cgroup capability status.
- `backend/tests/test_g04_sandbox_startup.py`: API, worker, combined, no-duplicate-probe, and exact-launch failure coverage.

## Evidence and tests

On the production-like default Docker profile (`SANDBOX_OS_ISOLATION=required`, combined role, production environment), focused G-04 tests passed:

- `test_required_startup_and_auto_execution_fail_closed`
- `test_disabled_production_is_forbidden_and_local_cannot_execute`
- `test_api_role_requires_queue_and_never_executes_locally`
- `test_worker_and_lifespan_refuse_startup`
- `test_startup_runs_one_profile_probe_and_candidate_entry_has_its_own_exact_probe`
- `test_api_role_startup_reports_delegation_without_local_execution_probe`
- `test_rejected_report_never_claims_isolation`

The focused command also ran G-05/G-06, sandbox, D-1/D-2, Cycle 4.6, and T-6 coverage: 86 passed. The full backend suite later passed 263 tests.

## Deployment and limitations

A worker deployment must run `python -m app.workers.start` and use `SANDBOX_SERVICE_ROLE=worker`; an API-only deployment must use `SANDBOX_SERVICE_ROLE=api` and `RQ_ASYNC=true`. Combined mode is gated by API startup and each actual candidate launch. Live PaaS startup was not tested.

## Verdict: PASS

Startup is executed for API/combined and worker processes, while every candidate launch still requires the exact effective-configuration probe. No configuration-only probe is treated as runtime proof.
