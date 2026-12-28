# P2 API Contract Remediation

## Scope and disposition

This change addresses only the two defects reproduced during P2 final integration acceptance:

- **DEF-FINAL-001:** run results with withheld, untrusted measurements returned HTTP 500 during response validation.
- **DEF-P2-ACCEPT-001:** candidate `measurement_status` was derived from a predicate that also required numerical correctness to pass.

Work was performed on `integration-p2-backend-recovery`, based on the supplied starting HEAD `ddc82b19f66921297bd5323bee1370f5baec4433`. The implementation commit is **`e546bbc690e2e2da0104330857c93776473a8ff4`**. No push, merge, deployment, release tag, production change, or unrelated extension modification was made.

## Reproduction before the fix

Before editing, the isolated backend image and disposable PostgreSQL/Redis services reproduced both defects:

```text
UNTRUSTED_RUN_HTTP=500
INCORRECT_CANDIDATE measurement_status=UNVERIFIED speedup=None rank=None
```

For DEF-FINAL-001, the run service returned `None` for untrusted performance fields, while `BenchmarkResponse` required non-null samples, timing values, and tracemalloc memory values. FastAPI response validation therefore raised an internal error instead of returning the deliberate redaction.

For DEF-P2-ACCEPT-001, `_evaluation_is_trusted()` combined three distinct checks: successful execution, passing numerical verification, and trusted measurement provenance. `_eval_to_response()` passed that combined result into `measurement_status()`. Thus failed correctness incorrectly changed measurement provenance to `UNVERIFIED`.

## Changes made

| File | Change |
| --- | --- |
| `backend/app/schemas/run.py` | Made baseline/candidate samples, median/minimum timing, and tracemalloc peak fields nullable. Existing service redaction and canonical `measurement_status` behavior are preserved. |
| `backend/app/services/candidates.py` | Split measurement provenance (`measurement_trusted`) from performance eligibility (`eligible`). Candidate `measurement_status` now describes provenance only. Timing, memory, speedup, and rank remain withheld unless execution succeeded, correctness passed, and measurement provenance is trusted. |
| `backend/tests/test_api.py` | Extended the run API integration test to check actual trusted measurements, then clear persisted provenance and assert HTTP 200 with all sensitive performance fields null and `UNVERIFIED`. |
| `backend/tests/test_candidate_generation.py` | Added trusted-measurement plus failed-correctness coverage, verified that performance/rank are suppressed, made the batch-winner test use a trusted but incorrect fast candidate, and covered invalid and missing provenance. |

No persistence schema or migration changed.

## Contract semantics

`measurement_status` reports measurement provenance. Correctness remains a separate gate on performance claims:

| Measurement provenance | Numerical correctness | Candidate `measurement_status` | Performance/speedup/rank |
| --- | --- | --- | --- |
| Trusted | Pass | `MEASUREMENT_VERIFIED` | Eligible subject to existing ranking conditions |
| Trusted | Fail | `MEASUREMENT_VERIFIED` | Suppressed |
| Missing/untrusted | Pass | `UNVERIFIED` | Suppressed |
| Invalid, explicitly failed provenance | Pass or fail | `MEASUREMENT_FAILED` | Suppressed |

Invalid or incomplete provenance does not become trusted. Ranking continues to use correctness-first eligibility; a trusted timing does not make an incorrect candidate eligible.

## API response examples

The pre-fix untrusted run request produced HTTP 500. After the fix it produces HTTP 200, preserving the explicit measurement status while withholding values:

```json
{
  "benchmark": {
    "measurement_status": "UNVERIFIED",
    "baseline_sample_seconds": null,
    "candidate_sample_seconds": null,
    "baseline_median_seconds": null,
    "candidate_median_seconds": null,
    "baseline_min_seconds": null,
    "candidate_min_seconds": null,
    "baseline_peak_tracemalloc_bytes": null,
    "candidate_peak_tracemalloc_bytes": null,
    "baseline_peak_rss_bytes": null,
    "candidate_peak_rss_bytes": null,
    "speedup": null,
    "runtime_improvement_percent": null,
    "memory_reduction_percent": null
  }
}
```

A verified run still returns its persisted samples and measurements with `measurement_status: "MEASUREMENT_VERIFIED"`; the regression test asserts these values are present. Run speedup and improvement fields remain conditional on both trusted provenance and a passing verification result. No replacement or fabricated values are generated.

For a candidate with trusted measurement provenance but failed numerical verification, the response now has the following semantics (timing values are suppressed):

```json
{
  "verification_status": "fail",
  "measurement_status": "MEASUREMENT_VERIFIED",
  "candidate_median_seconds": null,
  "speedup": null,
  "rank": null
}
```

## Regression and verification evidence

All commands below were run against the patched local integration candidate. Backend commands used a fresh Docker image built from this checkout and disposable PostgreSQL/Redis containers. The focused test bind-mounted this checkout's tests into the image.

### Backend

Focused API and candidate provenance/ranking tests:

```powershell
docker run --rm --network container:agnes-p2-remediation-db --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e SANDBOX_OS_ISOLATION=required -e SANDBOX_SERVICE_ROLE=combined -e ENVIRONMENT=production -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python agnes-p2-remediation:after -m pytest -p no:cacheprovider -o addopts='' -q tests/test_api.py tests/test_candidate_generation.py
```

Result: **14 passed in 17.65s**.

Complete backend suite:

```powershell
docker run --rm --network container:agnes-p2-remediation-db --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e SANDBOX_OS_ISOLATION=required -e SANDBOX_SERVICE_ROLE=combined -e ENVIRONMENT=production -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python agnes-p2-remediation:after -m pytest -p no:cacheprovider -o addopts='' -q
```

Result: **291 passed in 200.98s**.

T-6 trusted measurement regression suite:

```powershell
docker run --rm --network container:agnes-p2-remediation-db --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e SANDBOX_OS_ISOLATION=required -e SANDBOX_SERVICE_ROLE=combined -e ENVIRONMENT=production -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python agnes-p2-remediation:after -m pytest -p no:cacheprovider -o addopts='' -q tests/test_t6_trusted_measurements.py
```

Result: **16 passed in 19.05s**.

### Frontend

```powershell
npm run typecheck
npm run build
node --experimental-strip-types --test nucleus.test.ts p1-remediation.test.ts measurement-trust.test.ts
```

- Typecheck: **passed** (`tsc --noEmit`, 2.43s command wall time).
- Production build: **passed** (Vite built 1,586 modules; build reported 1.46s).
- Frontend logic and measurement trust tests: **28 passed, 0 failed**, 408.477ms test duration. Coverage includes legacy `measurement_trust_state` fallback and conflicting canonical/legacy values failing closed.

### Disposable PostgreSQL migration round-trip

Executed against `operatorlab_test` on disposable PostgreSQL 16, using the patched backend image:

```powershell
docker run --rm --network container:agnes-p2-remediation-db -e DATABASE_URL=postgresql+psycopg://operatorlab:operatorlab@localhost:5432/operatorlab_test -e JWT_SECRET=test-secret-at-least-32-characters --entrypoint alembic agnes-p2-remediation:after -c /app/alembic.ini downgrade base
docker run --rm --network container:agnes-p2-remediation-db -e DATABASE_URL=postgresql+psycopg://operatorlab:operatorlab@localhost:5432/operatorlab_test -e JWT_SECRET=test-secret-at-least-32-characters --entrypoint alembic agnes-p2-remediation:after -c /app/alembic.ini upgrade head
```

Both commands exited **0**. Downgrade ran `0003_onboarding_tour -> 0002_candidate_batches -> 0001_initial -> base`; upgrade ran `base -> 0001_initial -> 0002_candidate_batches -> 0003_onboarding_tour`.

`git diff --check` passed before commit.

## Remaining limitations and handoff

- This is local test evidence only; it does not establish production deployment behavior or release acceptance.
- G-07 cgroups v2 resource enforcement remains unverified/unavailable under the documented default Docker profile.
- A cloud `ExecutionProvider` remains absent/unprovisioned. No provider availability or cloud isolation claim is made.
- No conclusions are made about W04/W05/W07 or G10–G14 acceptance criteria.
- Independent Trae re-audit is still required. P2 is **not marked accepted**.

The code/test commit is **`e546bbc690e2e2da0104330857c93776473a8ff4`**. This report is a separate handoff artifact. The pre-existing untracked `P2_FINAL_INTEGRATION_ACCEPTANCE_REPORT.md` was preserved and not staged.
