# P2 Test Evidence

## Environment

- Worktree: isolated `integration-p2-backend-recovery` under `C:\Users\Rehan\AppData\Local\Temp\agnes-p2-integration`.
- Backend image: `agnes-p2-recovery:local`, built from merged backend Dockerfile (Python 3.12 slim; build succeeded).
- Backend test command uses Docker's default capability/seccomp profile and requested `SANDBOX_OS_ISOLATION=required`, `SANDBOX_SERVICE_ROLE=combined`, `ENVIRONMENT=production`. The harness uses `--network host` to access the configured test database. This is not evidence of Render deployment behavior.
- Frontend dependencies installed via `npm ci` earlier in this worktree.

## Results

### Focused backend

```powershell
docker run --rm --network host --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e SANDBOX_OS_ISOLATION=required -e SANDBOX_SERVICE_ROLE=combined -e ENVIRONMENT=production --entrypoint python agnes-p2-recovery:local -m pytest -o addopts='' -q tests/test_api.py tests/test_candidate_generation.py tests/test_t6_trusted_measurements.py tests/test_cycle45_config_integrity.py tests/test_cycle46_privilege_boundary.py
```

**PASS — 46 passed in 30.58s.** Includes API contract assertions for run `measurement_status`, candidate status and untrusted timing/rank suppression, T-6 adversarial cases, D-1/D-2 tests, and Cycle 4.6 privilege-boundary tests.

### Frontend

- `npm run typecheck` — PASS.
- `npm run build` — PASS (Vite production bundle generated).
- `node --experimental-strip-types --test nucleus.test.ts p1-remediation.test.ts measurement-trust.test.ts` — **PASS, 28 passed, 0 failed**.

### Full backend regression suite

Command:

```powershell
docker run --rm --network host --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e SANDBOX_OS_ISOLATION=required -e SANDBOX_SERVICE_ROLE=combined -e ENVIRONMENT=production --entrypoint python agnes-p2-recovery:local -m pytest -o addopts='' -q
```

**PASS — 291 passed in 135.24s (2:15).** No failures/errors were reported.

## Migration/API checks

No migration was introduced. Existing migrations are `0001_initial.py`, `0002_candidate_batches.py`, `0003_onboarding_tour.py`. API integration tests exercise run results through the test database and verify canonical response status. A standalone Alembic upgrade/downgrade run was not executed.

## Infrastructure evidence and blockers

Default image runtime inspection: `/sys/fs/cgroup` mount is cgroup v2 `ro,nosuid,nodev,noexec`; therefore no writable delegated cgroup and no per-job cgroups. Do not claim cgroups v2 enforcement. The backend container itself runs UID 0 with nonzero `CapEff`; candidate-level drop/namespace tests are the relevant evidence for child execution, not proof that the service container is rootless. No actual cloud ExecutionProvider credentials or provider endpoint are configured, so external execution is unavailable and was not simulated.

## Baseline caveat

Prior pre-patch backend suite reached 100% under quiet pytest settings but provided no count because repository `pytest.ini` adds quiet flags. Current exact results are captured with `-o addopts=''`. No hidden baseline count is claimed.

## Commit and disposition

The source/API/frontend implementation is recorded in code commit `bcb575744ba7efc53fd8c4425db150f0536f1ebf`; reports are committed separately. No push, merge into main, or deployment was performed.


