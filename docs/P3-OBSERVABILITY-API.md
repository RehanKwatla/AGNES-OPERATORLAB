# P3 Observability API Contract (Provisional)

This document describes the backend response fields consumed by the P3 frontend. No canonical, versioned G16/G17/G19 requirement register was found in the repository or shared coordination records. These semantics implement the supplied mission text and remain provisional pending an authoritative register.

## Run benchmark observability (G16/G17)

`RunResults.benchmark.baseline_metadata` is either an object or `null`. The object identifies the pinned source (`source_id`, `source_sha256`), records `selection_reason` and `validity_status`, and reports `previous_run_comparability` with an optional `previous_run_id`. `expiry_status` remains `no_expiry_policy_defined`; this contract does not invent an expiry rule. Missing historical metadata is represented as `null` or `unknown`, never synthesized.

`RunResults.benchmark.reliability` is either an object or `null` and includes:

| Field | Meaning |
| --- | --- |
| `status` | `stable`, `noisy`, or `insufficient_data`; advisory only. |
| `sample_counts`, `raw_sample_counts` | Raw number of supplied samples per side. `null` means sample list was absent; zero means it was present and empty. |
| `finite_sample_counts`, `invalid_sample_counts` | Finite values and invalid/non-finite values observed per side. Invalid values are not removed from the raw count. |
| `raw_samples_status` | `populated`, `partial`, `empty`, or `missing`. Partial means one side is absent/empty while the other has data. |
| `raw_samples_retained` | True only when both raw sample arrays exist and are non-empty. It does not assert that every value is valid. |
| `sample_validity_status` | `valid`, `invalid`, `empty`, or `missing`. |
| `*_coefficient_of_variation` | Sample standard deviation divided by median, or null if undefined or any value in that side is invalid. |
| `outlier_method`, `outlier_threshold`, `*_outlier_count` | Modified z-score using median absolute deviation (MAD), conventional screening cutoff 3.5. Count is null below three samples or when any sample is invalid. |
| `observed_signals` | Explicit signal names for host pressure, high CV, outliers, or invalid samples. |
| `host_load_per_effective_cpu`, `host_available_memory_ratio` | Nullable host observations; unavailable values stay null. |

MAD outlier screening complements CV because a single extreme point can sit just below a CV threshold. For zero MAD, deviations beyond `max(abs(median) * 1e-9, 1e-12)` are counted. This is an advisory screen, not a calibrated error probability. Raw sample values remain in the existing benchmark sample fields. A non-finite sample causes the main benchmark summary to fail explicitly rather than persisting invalid JSON numbers as ordinary measurements.

## Candidate batch usage (G19)

`CandidateBatch.token_usage` reports batch totals only when the provider supplied complete compatible values and there are no failed or retry-unknown requests. Otherwise totals remain null. `usage_status` communicates `pending`, `reported`, `partial`, or `usage_unavailable`.

`requests[]` is the authoritative provider-request view: request index, provider/model identifiers, status, retry count, candidate IDs, and provider-reported nullable token counts. Failed requests and requests without usage remain visible with null counts. `candidate_usage[]` links candidates to requests. For multi-choice responses, the row has `usage_status: shared_request`, `aggregation_scope: shared_provider_request`, and null candidate-level counts. Counts are never divided or copied across choices.

Provider usage records are committed under the owning batch before candidate-artifact persistence and numerical evaluation. Later artifact/evaluation failures therefore leave the known provider request usage attached to the logical batch. A unique `(batch_id, request_index)` key rejects duplicate usage events. Token counts from failed retry attempts are unknown unless the provider reports them and are not invented.

## UI presentation

The product should render missing data as `unavailable`, `unknown`, or `—`, not zero. It should show request-level usage and shared-request association, but never expose prompts or credentials. Reliability is diagnostic context and does not alter correctness, trust, speedup, or ranking.
