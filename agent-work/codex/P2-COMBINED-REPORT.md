# AGNES OperatorLab — P2 Backend Recovery & Integration

**Combined report** · Source/API/frontend commit: `bcb575744ba7efc53fd8c4425db150f0536f1ebf` · Reports commit: `43eaafa0177a2928718d859dd22bf651d8c92692`

This document combines the backend integration baseline, branch record, T-6 verification, numerical validation, and test evidence.
---

# P2 Backend Integration Baseline

**Status: IMPLEMENTED BASELINE; P2 REQUIREMENTS BLOCKED; NOT RELEASED**

## Scope and specification status

The P2 coordination contract assigns W04/W05/W07 to Antigravity, G10/G11/G12 to Codex, and G13/G14 to Trae. It gives no requirement definitions or acceptance criteria. The shared register search and independent agent reports found 0/8 canonical definitions. Therefore no G10–G12 implementation is claimed. W04/W05/W07 remain Antigravity-owned; G13/G14 remain Trae-owned and require an independent reviewer other than Trae. The integration gate cannot pass without the canonical register and review evidence.

## Integration baseline

Isolated local branch: `integration-p2-backend-recovery`, based on `origin/main` at `5d38122fcf4161f120b46e925d0a8b1495355a37`. It includes the feature line at `151b1a478ab18046f9b7a6d62d3fc1d72b1020cc` and P1 backend/T-6 line through `b2492fc227a17060a8484b9bdf3686229db9862b`. Integration source/API/frontend patch commit: `bcb575744ba7efc53fd8c4425db150f0536f1ebf` (parent `080f9f08464b0a1344cdcc964ffc24ec62a87f7f`). The five reports are committed separately. No source on the shared `D:\codered` feature checkout was changed. Nothing was pushed, merged into main, or deployed.

Main + feature had conflicts in `src/App.tsx`, `src/api/client.ts`, `src/hooks/useLab.ts`, and `src/live-panels.tsx`. Feature + P1/P1.3 had backend sandbox/config/jobs/Docker/test and the same frontend conflict areas. Resolution is isolated and preserves both onboarding/Pricing and Nucleus/P1 behavior. The feature Nucleus prompt builder was restored after a P1 conflict caused test collection failure. Exact choices and history are in `P2-BRANCH-INTEGRATION.md`.

## T-6/API contract

Canonical API field: `measurement_status`, matching trusted engine case records. This choice was proposed by Antigravity and independently confirmed by Trae. Run and candidate summaries previously emitted neither public status field (candidate raw case detail had the canonical field); this patch exposes it on candidate evaluation and run benchmark responses. Values are derived from persisted case provenance and the existing run trust predicate. Untrusted metrics/ranks remain null. No database migration is needed because cases are stored in existing JSONB fields. Frontend accepts `measurement_trust_state` only as a legacy fallback and rejects conflicting values.

T-6 implementation uses parent-owned `host_wall_process` measurement, isolated worker processes, protected nonce/destination handling, record hashes/provenance checks, and fail-closed result publication. See `P2-T6-VERIFICATION.md` for direct test evidence and limits.

## Numerical and API behavior

Existing operator-specific oracle/output validation and correctness-first ranking are preserved. New response tests assert canonical status and suppression of untrusted speedup/rank. API integration asserts verified measurement status for run results. Full details and numerical suite commands are in `P2-NUMERICAL-VALIDATION.md` and `P2-TEST-EVIDENCE.md`.

## Persistence and migrations

No schema field or migration is required for `measurement_status`: status is derived from already persisted `cases` JSONB and run environment trust checks. Existing migrations found: 0001 initial, 0002 candidate batches, and 0003 onboarding tour. No migration ordering change was made. Migration upgrade/downgrade was not separately run in this integration task; API DB tests exercise the configured test database schema, so a migration-specific claim is not made.

## Infrastructure and blockers

- G-07 cgroups v2: unavailable in the tested default Docker profile. `/sys/fs/cgroup` is mounted `ro`; per-job cgroup creation/resource-controller writes are not possible. Do not claim cgroup enforcement.
- Namespace/Bubblewrap isolation: default hosting constraints have previously failed the required probe; execution must fail closed. This local integration does not establish PaaS support.
- External execution provider: not implemented/provisioned or credentialed. No cloud execution result is simulated.
- P2 definitions: absent. Implementing G10–G12 without canonical criteria would be speculative.
- Antigravity's latest frontend work in the shared checkout was uncommitted and had no commit SHA. This isolated baseline includes its confirmed public-field policy through independently implemented equivalent changes; it does not claim to integrate those uncommitted files verbatim.

## Security/compatibility implications

The status field reports measurement trust, not correctness. UI and backend still require numerical verification to pass before publishing speedups. A trusted measurement can accompany a failed correctness result, but the speedup remains withheld. Legacy field disagreement fails closed. API field addition is additive; clients that ignore it remain compatible. No auth contract or database migration changed.

## Rollback

Discard the isolated local integration branch/worktree or revert the specific local integration commits. Since nothing was pushed/deployed and original worktrees were preserved, production rollback is not applicable. Do not promote this branch until P2 definitions, infrastructure capability evidence, complete test output, and independent integration review are available.

---

# P2 Branch Integration Record

## Remote state captured

- `origin/main`: `5d38122fcf4161f120b46e925d0a8b1495355a37`
- `origin/feature/nucleus-sampling-expansion`: `151b1a478ab18046f9b7a6d62d3fc1d72b1020cc`
- `origin/p1-3-trusted-measurement`: `b2492fc227a17060a8484b9bdf3686229db9862b`
- `origin/p1-backend-correctness`: `5742a03731cac83e236fe4f0fd7cb32808ae36b5`
- `origin/cycle4.6-privilege-separation`: `33dcc408bc947114605c339fa6c5169643211d47`
- Shared merge base reported by branch graph: `f82c2708c105434fbb646251652c8e7a6060eb44`.

Current shared feature checkout HEAD remains `151b1a478ab18046f9b7a6d62d3fc1d72b1020cc` with other agents' uncommitted work; source was not edited. Coordination updates were appended to `D:\codered\agent-communication\channel.txt`. P1 backend worktree was not modified. P1.3 source commit was preserved. Main already contains the MCP production-ready merge and latest Pricing/onboarding functionality.

## Proposed branch

Local isolated worktree: `C:\Users\Rehan\AppData\Local\Temp\agnes-p2-integration`.
Branch: `integration-p2-backend-recovery`, based on `origin/main`.
Local integration commits: `1053c85` (main + feature), `6f615a5` (P1 backend + P1.3), `080f9f0` (restore feature Nucleus prompt-builder contract after merge conflict). API/frontend integration patch commit: `bcb575744ba7efc53fd8c4425db150f0536f1ebf`, parent `080f9f08464b0a1344cdcc964ffc24ec62a87f7f`.

## Conflict resolutions

- Main + feature conflict sites: `src/App.tsx`, `src/api/client.ts`, `src/hooks/useLab.ts`, `src/live-panels.tsx`.
- Feature + P1/P1.3 conflict surface also included Docker/deployment, backend sandbox/config/jobs and tests.
- Merges were done only in this worktree. Feature-side resolution was favored for feature-owned Nucleus files; main onboarding/Pricing behavior was restored and verified by frontend typecheck/build.
- The P1 line replaced prompt builder contents in a way that caused `ImportError: cannot import MASTER_OPTIMIZATION_SYSTEM_PROMPT` in feature Nucleus tests. `backend/app/ai/prompt_builder.py` was restored from the feature commit in a separate local commit; P1.3 did not require those prompt changes.
- API contract patch adds one public canonical `measurement_status`, from persisted engine case provenance. No schema migration is required. Frontend accepts the legacy spelling only for compatibility and fails closed on mismatch.

## Dependency/compatibility check

Migrations present: 0001 initial, 0002 candidate batches, 0003 onboarding tour. No migration conflict found and none was added. Backend JSONB case records already carry the trust status. Main+feature frontend compile and bundle pass after restoring auth IDs, onboarding state, and `runExperiment` hook behavior. Backend image builds. Focused API and candidate tests pass. Full-suite and final commit status are recorded in `P2-TEST-EVIDENCE.md`.

## Release disposition

This is a proposed local branch only. No push, merge into `main`, production deployment, or branch deletion occurred. Integration is not acceptance-complete because 0/8 P2 definitions are available, independent post-patch review is pending, default Docker cgroups are read-only, and no external provider is provisioned. Preserve all source branches.

---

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

---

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

---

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
