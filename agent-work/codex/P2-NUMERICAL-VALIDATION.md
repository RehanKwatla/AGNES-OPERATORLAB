# P2 Numerical Validation

## Scope

P2 G10/G11/G12 definitions and acceptance criteria were not found in the canonical shared register or searched repository/remote histories. Numerical work specific to those IDs is therefore **BLOCKED**; no acceptance behavior was invented.

The integrated backend retains P1 correctness and operator-specific validation, independent reference calculations, output contract checks, and correctness-first ranking. Candidate evaluations are eligible for ranking only when execution succeeds, numerical verification passes, candidate timing exists, and every case satisfies trusted measurement provenance. The added canonical measurement response field does not change numerical semantics.

## Regression evidence

Focused command (documented default Docker profile for backend process; host networking used for the configured test DB):

```powershell
docker run --rm --network host --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e SANDBOX_OS_ISOLATION=required -e SANDBOX_SERVICE_ROLE=combined -e ENVIRONMENT=production --entrypoint python agnes-p2-recovery:local -m pytest -o addopts='' -q tests/test_api.py tests/test_candidate_generation.py tests/test_t6_trusted_measurements.py tests/test_cycle45_config_integrity.py tests/test_cycle46_privilege_boundary.py
```

Result: **46 passed in 30.58s**. The selected tests cover run correctness/failure, candidate ranking and untrusted metrics, trusted measurement provenance and attacks, configuration parity/cache integrity, and privilege boundaries. Full backend suite result is in `P2-TEST-EVIDENCE.md`.

Frontend verification: `npm run typecheck`, `npm run build`, and `node --experimental-strip-types --test nucleus.test.ts p1-remediation.test.ts measurement-trust.test.ts`; result **28 passed, 0 failed**. New frontend cases cover canonical measurement status and disagreement with the legacy name.

## Not claimed

These tests do not validate unspecified G10–G12 criteria, production-scale numerical behavior, a live external provider, or cgroups v2 enforcement. Independent numerical oracle tests are part of the full existing suite but are not a substitute for the missing P2 register.

