# P3 UI Integration Contract — G16/G17/G19

## Scope and status

This contract supports the P3 observability UI in the Codex branch `p3-g16-g17-g19`. G16/G17/G19 have no canonical versioned definitions in the currently available repository/shared records; the contract is provisional and does not invent baseline expiry behavior. It does not change Antigravity’s isolated worktree.

## G16 — Baseline context

Read `RunResults.benchmark.baseline_metadata`:

- Show source ID/hash when present.
- Show `validity_status`, `selection_reason`, and `previous_run_comparability`.
- Show previous run ID when present.
- Show missing/unknown metadata as “unavailable” or “unknown”.
- Render `expiry_status: no_expiry_policy_defined` verbatim; do not infer an expiry interval.

## G17 — Reliability context

Read `RunResults.benchmark.reliability`:

- Show reliability status, raw sample counts, retention state, sample validity, CV and outlier counts.
- Show `observed_signals` and available host observations.
- Render missing numeric observations as “unavailable”, not zero.
- Treat reliability as diagnostics only. It does not certify correctness or change trusted speedup/ranking.
- If reliability object is null, show an explicit unavailable state.

## G19 — Token usage

Read `CandidateBatch.token_usage`:

- Show batch input/output/total counts only when provided; null stays “unavailable”.
- Show `usage_status`, request count, failed request count and missing usage count.
- Display per-request provider/model/status/counts from `requests[]`.
- For `candidate_usage[]` entries with `shared_request`, show that usage belongs to the provider request and is shared; do not allocate or divide counts by candidate.
- Do not expose prompt contents, API credentials, or headers.

## Implemented UI locations

- `LiveExecution` in `src/live-panels.tsx`: baseline identity/validity/reason/comparability and reliability/environment observations.
- `NucleusBatchPanel` in `src/components/NucleusBatchPanel.tsx`: batch and request-level token usage, missing/failed/unavailable state, and shared-request note.

The Codex worktree mounts `NucleusBatchPanel` in `LiveOptimization` so the data is visible in this branch. Antigravity’s G15 branch also owns a mount in `src/live-panels.tsx`; integration must retain exactly one mount and preserve G15’s existing UI behavior. No edit was made to Antigravity’s isolated worktree.
