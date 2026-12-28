# P3 G19 Remediation Report

**Branch:** `p3-g16-g17-g19`  
**Pre-edit HEAD:** `2cc8b7495dfd344b6f712b2cae5f4a2b49e4fb6d`  
**Status:** Implementation in progress pending full regression gates and Trae re-audit.  
**Specification:** No canonical G19 register entry was found. This report applies the supplied remediation mission provisionally.

## Root cause

`run_candidate_batch_pipeline()` added `ProviderRequestUsage` rows to the same SQLAlchemy transaction as candidate artifacts and evaluations, then committed only after candidate execution and ranking. A successful provider response followed by a non-provider evaluation exception caused the worker to roll back the session, losing already known provider usage. Candidate persistence failure could roll back the same usage row as well.

## Change and accounting contract

After generation returns and the batch’s provider request records are known, the pipeline now commits those usage records before adding candidate artifacts or entering the sandbox/evaluator. They remain associated with `batch_id`, request index, provider response, and generated candidate IDs. Candidate artifact or numerical evaluation failure after this point cannot erase provider usage. The existing unique `(batch_id, request_index)` database constraint prevents duplicate usage events for the same logical request.

Accounting distinctions remain:

- Provider-reported request counts remain request-scoped.
- Missing counts remain null, not zero.
- Failed requests remain failed with unavailable counts.
- Retry counts are reported when known; token usage from failed retries remains unknown and batch totals are withheld when retry consumption makes totals incomplete.
- Multi-choice requests remain `shared_request` at candidate level, with null per-candidate counts; totals are not divided among candidates.
- No live provider was contacted; usage behavior is exercised with mocks.

## Files changed

- `backend/app/services/candidates.py` — durable usage commit before artifact persistence/evaluation.
- `backend/tests/test_candidate_generation.py` — simulates candidate persistence and evaluation failures after usage commit and verifies the usage record remains in the durable commit set.
- `backend/tests/test_candidate_api_and_jobs.py` — exercises the database uniqueness guard against a duplicate batch/request usage event in the existing provider-mocked end-to-end flow.
- `src/components/NucleusBatchPanel.tsx` — displays batch/request counts and failed/missing states, and labels shared request usage without allocating it per candidate.
- `src/live-panels.tsx` — mounts the batch panel in the Codex P3 worktree and renders run-side observability.
- `src/api/client.ts`, `docs/P3-OBSERVABILITY-API.md` — API/client semantics.

## Focused test evidence

```text
python -m pytest -p no:cacheprovider -o addopts='' -q tests/test_p3_reliability.py tests/test_candidate_generation.py
30 passed, 0 failed, 14 warnings, 2.88s
```

The complete backend suite ran in disposable Docker/PostgreSQL 16/Redis 7: 314 passed, 0 failed in 260.64s, including the database-backed duplicate `(batch_id, request_index)` insertion rejection and existing worker/provider failure, partial generation, retries, and P2 ranking/trust regressions. Migration upgrade/downgrade/upgrade passed; frontend typecheck/build and 28 existing tests passed. Commands are in [P3 test evidence](P3-TEST-EVIDENCE.md). Independent Trae re-audit remains pending.

## Risks and limitations

- The usage commit is a separate durability boundary. If the database itself is unavailable when this commit is attempted, the provider consumption may still be unrecorded; code cannot durably persist an event without an available durable store. The failure path must remain explicit.
- The provider response is only known after the call returns. A process crash between provider consumption and recording the response remains an unavoidable uncertainty without provider-side idempotency/usage reconciliation.
- A crash after usage commit but before artifact/evaluation completion may leave a failed/incomplete batch with valid request usage and no completed candidates. This is intentional and should be shown as partial/incomplete, not treated as an accounting mismatch.
- No live provider, hosted environment, or external billing ledger was validated.

## Verdict

**G19 rollback gap:** PASS for the supplied provisional mission tests: durable usage survives simulated artifact persistence/evaluation failure, and the database rejects duplicate usage events. Overall canonical G19 acceptance remains BLOCKED pending the missing versioned requirement definition and independent Trae review. Live provider usage remains unverified.
