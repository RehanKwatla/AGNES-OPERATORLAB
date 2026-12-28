# P3 G16/G17/G19 — Test Evidence

## Baseline and environment

- Frozen P2 source SHA: `e546bbc690e2e2da0104330857c93776473a8ff4`.
- Isolated branch/worktree: `p3-g16-g17-g19`, `C:\Users\Rehan\AppData\Local\Temp\agnes-p3-mission2`.
- Source commit tested: `0ec35cf2ba34e9db747b3706d94872a14fbf5391`.
- Backend: Docker image `agnes-p3-mission2:work`, Python 3.12 slim, source worktree bind-mounted at `/app`; disposable PostgreSQL 16 Alpine and Redis 7 containers, sandbox env `SANDBOX_OS_ISOLATION=required`, `SANDBOX_SERVICE_ROLE=combined`, `ENVIRONMENT=production`.
- Frontend: checkout npm dependencies; `@types/react-dom@19.3.0` was installed with `--no-save --no-package-lock` because the declared locked dependency was missing locally. `package.json` and lockfile were unchanged.

## Results

**Complete backend regression: 296 passed in 187.15s.** Exact command:

```powershell
docker run --rm --network container:agnes-p3-mission2-db --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e SANDBOX_OS_ISOLATION=required -e SANDBOX_SERVICE_ROLE=combined -e ENVIRONMENT=production -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python agnes-p3-mission2:work -m pytest -p no:cacheprovider -o addopts='' -q
```

**Focused P3 baseline/noise/token API and P2 trusted-measurement regression: 110 passed in 44.52s.** Exact command:

```powershell
docker run --rm --network container:agnes-p3-mission2-db --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e SANDBOX_OS_ISOLATION=required -e SANDBOX_SERVICE_ROLE=combined -e ENVIRONMENT=production -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python agnes-p3-mission2:work -m pytest -p no:cacheprovider -o addopts='' -q tests/test_api.py tests/test_candidate_api_and_jobs.py tests/test_candidate_generation.py tests/test_nucleus_sampling_audit.py tests/test_phase5_reliability_security.py tests/test_ns1_ns2_nucleus_track.py tests/test_t6_trusted_measurements.py tests/test_p3_reliability.py
```

The focused set includes API baseline validity/comparability, sample reliability, usage aggregation and candidate association, missing usage, retry and unsupported-request accounting, and P2 T-6 tests.

**Disposable PostgreSQL migration:** `downgrade base` and `upgrade head` both exited 0 on `operatorlab_test`; upgrade reached `0004_p3_telemetry`. Exact commands:

```powershell
docker run --rm --network container:agnes-p3-mission2-db -e DATABASE_URL=postgresql+psycopg://operatorlab:operatorlab@localhost:5432/operatorlab_test -e JWT_SECRET=test-secret-at-least-32-characters --entrypoint alembic agnes-p3-mission2:work -c /app/alembic.ini downgrade base
docker run --rm --network container:agnes-p3-mission2-db -e DATABASE_URL=postgresql+psycopg://operatorlab:operatorlab@localhost:5432/operatorlab_test -e JWT_SECRET=test-secret-at-least-32-characters --entrypoint alembic agnes-p3-mission2:work -c /app/alembic.ini upgrade head
```

**Frontend contract checks:**

```powershell
npm run typecheck
npm run build
node --experimental-strip-types --test nucleus.test.ts p1-remediation.test.ts measurement-trust.test.ts
```

Typecheck and build passed; frontend tests: **28 passed, 0 failed**. Vite production build completed successfully. The `src/live-panels.tsx` sample display now handles withheld null values.

## Failed attempt and correction

The first disposable migration attempt failed because the initial Alembic revision id exceeded the existing `version_num VARCHAR(32)`. It was shortened to `0004_p3_telemetry`; fresh downgrade/upgrade and full backend tests then passed. This was isolated test infrastructure only.

## Evidence limits

All provider responses are mocked. No live provider or production system was contacted. G16/G17/G19 canonical register entries are absent, and Trae independent review has not yet occurred. See [defect register](P3-DEFECT-REGISTER.md).

## Remediation Mission 2 — fresh evidence

The following commands were run after the G17/G19 and observability UI edits. They supersede earlier baseline counts for the edited files.

### Backend focused and full suite

Local focused G17/G19 test set from `backend/` (Windows Python 3.14):

```powershell
python -m pytest -p no:cacheprovider -o addopts='' -q tests/test_p3_reliability.py tests/test_candidate_generation.py
```

Result: **30 passed, 0 failed, 14 dependency deprecation warnings, 2.88s**. This covers stable and insufficient sample sets, high variance, isolated 80% spike, repeated outliers, absent/empty/partial raw arrays, NaN/+Inf/-Inf/mixed samples, strict summary validation, and simulated provider-usage survival through candidate-artifact/evaluation failures.

Complete backend suite (Docker image Python 3.12; fresh disposable PostgreSQL 16 + Redis 7; sandbox env required/combined/production):

```powershell
docker run --rm --network container:agnes-p3-remed-db --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e SANDBOX_OS_ISOLATION=required -e SANDBOX_SERVICE_ROLE=combined -e ENVIRONMENT=production -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python agnes-p3-mission2:work -m pytest -p no:cacheprovider -o addopts='' -q
```

Result: **314 passed, 0 failed in 260.64s**. The full suite includes API and batch response serialization, database duplicate usage guard, provider failure/retry accounting, P2 T-6 trusted measurement, correctness-first ranking and all other backend regressions. No live provider was used.

### Migration roundtrip

On the disposable PostgreSQL database `operatorlab`, using Python 3.12 image and env `DATABASE_URL=postgresql+psycopg://operatorlab:operatorlab@localhost:5432/operatorlab` plus a test-only JWT setting:

```powershell
docker run --rm --network container:agnes-p3-remed-db --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e DATABASE_URL=postgresql+psycopg://operatorlab:operatorlab@localhost:5432/operatorlab -e JWT_SECRET=local-test-secret-32-characters-min -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python agnes-p3-mission2:work -m alembic upgrade head
docker run --rm --network container:agnes-p3-remed-db --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e DATABASE_URL=postgresql+psycopg://operatorlab:operatorlab@localhost:5432/operatorlab -e JWT_SECRET=local-test-secret-32-characters-min -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python agnes-p3-mission2:work -m alembic downgrade 0003_onboarding_tour
docker run --rm --network container:agnes-p3-remed-db --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e DATABASE_URL=postgresql+psycopg://operatorlab:operatorlab@localhost:5432/operatorlab -e JWT_SECRET=local-test-secret-32-characters-min -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python agnes-p3-mission2:work -m alembic upgrade head
```

All three commands exited 0. The run went from `0003_onboarding_tour` to `0004_p3_telemetry` and back, then forward again. Mission 2 adds no migration.

### Frontend

```powershell
npm run typecheck
npm run build
node --experimental-strip-types --test measurement-trust.test.ts nucleus.test.ts p1-remediation.test.ts
```

Typecheck exit 0; Vite production build exit 0 (1,587 modules; 2.68s); **28 tests passed, 0 failed** (542.7248ms). `npm test -- --run` was attempted and returned `Missing script: "test"`; this branch has no npm test script or Vitest dependency, so the checked-in Node test files were executed directly.

## Mission 2 limits

- G16/G17/G19 canonical definitions remain missing, so acceptance against official criteria is blocked.
- The run-side observability and batch token UI are implemented in the Codex worktree. `src/live-panels.tsx` is also edited by Antigravity’s separate G15 worktree; reconciliation must retain one `NucleusBatchPanel` mount and both owners’ behavior.
- Mock provider tests do not establish live-provider accounting or billing correctness.
- This evidence is local to the isolated P3 worktree and does not imply production readiness.
