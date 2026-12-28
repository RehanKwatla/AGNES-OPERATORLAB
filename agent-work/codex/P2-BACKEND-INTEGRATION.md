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

