# P3 G19 — Batch-Level Token Telemetry

## Scope and specification status

**Canonical G19 register definition:** not found. This implementation follows the detailed mission text provisionally. Shared baseline: `e546bbc690e2e2da0104330857c93776473a8ff4`. Implementation: `0ec35cf2ba34e9db747b3706d94872a14fbf5391`.

## Data model and lifecycle

Migration `0004_p3_telemetry` adds `provider_request_usage`, with one row per represented request: batch id, unique request index within the batch, provider hostname (no URL credentials), model, provider response id, associated candidate ids, request/usage status, provider-reported input/output/total/cached tokens, retry count, and sanitized error code. A uniqueness constraint on `(batch_id, request_index)` prevents duplicate request rows. Batch deletion cascades; historical rows otherwise remain.

Usage parsing rejects booleans, negative values, and non-integers. It does not infer missing counts. For a multi-choice provider response, provider counts stay on the request record. Candidate summaries do not receive an arbitrary share; `token_usage.candidate_usage` identifies each linked candidate as `shared_request` with null candidate counts. A single-choice request can expose its provider-reported counts for its candidate.

`GET /api/v1/candidates/batches/{batch_id}` exposes `token_usage` with status, request and failed counts, missing-usage count, nullable batch totals, per-request details, and per-candidate associations. A batch total is returned only when every represented request provides that field with no failed/unknown retry usage. Total tokens are aggregated only from provider-supplied `total_tokens`; no input/output sum is relabeled as provider-reported total. There is no cost estimate because pricing is not configured.

Retries are represented as one logical request record with `retry_count`. Only usage in the final provider response is retained; if retry count is nonzero, usage is marked partial because failed retry attempts may have unknown billing. The final response is not counted once per retry. Unsupported-`n` probes and failed fallback requests are represented without token values. Fatal provider errors record unavailable usage when a request was attempted; missing API configuration creates no fictitious provider request. Prompt contents and API keys are not stored in telemetry.

## Evidence and limitations

Tests cover request-level usage for five returned choices, `shared_request` candidate records, missing usage, unsupported-`n` fallback accounting, retry uncertainty, fatal provider failure, and pending async batches. Exact commands/results are in [P3 test evidence](P3-TEST-EVIDENCE.md).

**Mission-scope verdict:** the storage, aggregation, API contract, no-invented-count behavior, and mocked provider lifecycle tests are locally verified. No live provider was contacted. Providers that do not return usage remain explicitly unavailable; token usage for failed retry attempts cannot be recovered unless the provider supplies it. Independent Trae testing is outstanding.
