# P2 T-6 Trusted Measurement Verification

## Contract

`measurement_status` is the canonical public name. Antigravity proposed it; Trae independently traced persistence and confirmed the backend case-record spelling. Previously it was present only in per-case JSON records, not run benchmark or candidate evaluation summaries. The isolated integration adds it to both response paths; candidate/run metrics remain gated by provenance. Frontend legacy fallback to `measurement_trust_state` is transitional only and conflicting values fail closed.

## Trust boundary

The integrated P1.3 path measures candidate work from the parent process using `host_wall_process`; candidate-reported times are not accepted. Candidate execution is in a worker subprocess. Trusted measurement records are created/validated outside candidate-controlled output, with nonce/destination protections, write-last record handling, record digests, abnormal-exit/timeout handling, and verification before persistence/publication. `has_trusted_case_measurements` requires a nonempty complete case list, `measurement_method == host_wall_process`, `measurement_verified is True`, status `MEASUREMENT_VERIFIED`, and valid SHA-256 provenance for reference, baseline, and candidate records. Run API trust additionally applies the existing built-in-source policy for historical/internal `perf_counter` results. Speedup/rank/timing output is withheld when the predicate fails.

Process separation alone is not represented as sufficient evidence: the integrated tests exercise file/path tampering, candidate output injection, exit and malformed record cases, provenance, and publication gating. Trae's P2 report records an independent adversarial probe against the proposed baseline: a forged 1 ns attempt was rejected. This is agent-reported evidence, not a fresh independent review of the final API patch (`bcb5757`).

## Evidence executed here

Docker image built from integrated backend. Focused command:

```powershell
docker run --rm --network host --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e SANDBOX_OS_ISOLATION=required -e SANDBOX_SERVICE_ROLE=combined -e ENVIRONMENT=production --entrypoint python agnes-p2-recovery:local -m pytest -o addopts='' -q tests/test_api.py tests/test_candidate_generation.py tests/test_t6_trusted_measurements.py tests/test_cycle45_config_integrity.py tests/test_cycle46_privilege_boundary.py
```

Result: **46 passed in 30.58s**. This includes T-6 regressions, D-1/D-2 integrity, privilege boundary, candidate ranking, and API run output. API tests now assert canonical run status; candidate response tests assert trusted status and suppression for untrusted timing/rank.

Frontend conflict behavior was exercised by `measurement-trust.test.ts`: canonical status accepted; canonical/legacy disagreement returns `MEASUREMENT_FAILED`; candidate speedup is withheld on disagreement. Frontend suite: **28 passed**.

## Limitations

The full backend-suite result is reported in `P2-TEST-EVIDENCE.md`. The tested container is a local Docker environment; this does not prove Render/PaaS namespace support or independent hostile-host isolation. No external execution provider is available. The final API patch has not had an independent post-patch Trae review. T-6 is integrated in the proposed local baseline, but production readiness is not claimed.


