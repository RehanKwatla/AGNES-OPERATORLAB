# P3 Remediation Defect Closure Register

**Pre-edit branch/HEAD:** `p3-g16-g17-g19` / `2cc8b7495dfd344b6f712b2cae5f4a2b49e4fb6d`  
**Canonical requirement status:** G16/G17/G19 register entries were not found in the repository or shared records. Provisional mission criteria are used; no official P3 acceptance claim is made.

| Defect / scope | Root cause | Current implementation | Evidence state | Verdict |
| --- | --- | --- | --- | --- |
| DEF-P3-G17-01: 80% spike called stable | CV-only threshold missed isolated spike (`CV≈0.4619 < 0.5`). | Added MAD modified-z screen (3.5) alongside CV; zero-MAD fallback catches isolated/repeated deviations. | Focused tests added; prior focused run passed before final extra cases. Fresh full evidence pending. | Implemented; provisional / pending full suite and Trae. |
| DEF-P3-G17-02: raw retention always true | Hardcoded flag; absent arrays collapsed to empty. | True only when both arrays are present and non-empty; explicit missing/empty/partial/populated state. | Focused tests added; fresh full evidence pending. | Implemented; provisional / pending full suite and Trae. |
| DEF-P3-G17-03: NaN/Inf silently filtered | CV filtered non-finite values while counts used original length. | Separate raw/finite/invalid counts; invalid aggregate statistic is null; invalid benchmark summary raises. | Focused tests for NaN, +Inf, -Inf, mixed samples added; fresh full evidence pending. | Implemented; provisional / pending full suite and Trae. |
| G19 post-generation rollback gap | Usage rows shared transaction with candidate artifacts/evaluation. | Commit request usage under batch before candidate persistence/evaluation. | Simulated candidate-persistence/evaluation failures added; DB duplicate-key regression added. Fresh execution pending. | Implemented; provisional / pending backend suite and Trae. |
| G16/G17 UI absent | API fields typed but not rendered in product. | Live run panel renders baseline/reliability/environment observations. | Typecheck passed after initial UI patch; refreshed build/tests pending. | Implemented in Codex worktree; integration conflict with G15 mount must be reconciled. |
| G19 UI absent | Batch usage types existed without UI. | Candidate batch panel shows batch/request usage and shared-request association. | Typecheck passed after initial UI patch; refreshed build/tests pending. | Implemented in Codex worktree; frontend tests pending. |
| G16 expiry policy | No canonical policy located. | Retained `no_expiry_policy_defined`; no invented policy. | Specification search and prior Trae audit support gap. | BLOCKED pending canonical register. |
| Live provider usage | No live provider validation available/authorized. | Mocked provider accounting only. | No live provider evidence. | UNVERIFIED; no production/billing claim. |

## Cross-branch coordination

Proposed additive reliability fields and G19 durability semantics were announced in `agent-communication/channel.txt`. Codex did not modify Antigravity’s isolated branch. Both G15 and G16/G17/G19 branches touch the `NucleusBatchPanel` mount in `src/live-panels.tsx`; integration must preserve one mount and G15 automation/UI work.

## Release boundary

No push, merge, deployment, release tag, or production change is performed by this remediation. Official P3 completion remains blocked by the absent canonical definitions, pending full regression evidence, and independent Trae re-audit.
