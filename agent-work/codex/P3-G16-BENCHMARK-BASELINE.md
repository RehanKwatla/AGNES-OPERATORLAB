# P3 G16 — Benchmark Baseline Framing

## Scope and specification status

**Canonical G16 register definition:** not found in the available repository. This report implements the detailed mission text as a **provisional interpretation**; it does not invent an expiry policy. Shared baseline: `e546bbc690e2e2da0104330857c93776473a8ff4`. Implementation: `0ec35cf2ba34e9db747b3706d94872a14fbf5391` on isolated branch `p3-g16-g17-g19`.

## Baseline metadata and API

`BenchmarkResult` now stores nullable `baseline_metadata` and `reliability` JSONB columns. Each new benchmark records:

- Pinned baseline source id and SHA-256, selection reason, and validity status (`valid`, `missing`, or `hash_mismatch`). Validity checks the source id and hash pinned in the run snapshot against the source used by the worker.
- Source creation time and age at run time, warmups excluded, and raw baseline sample count.
- Stable workload and execution-environment fingerprints.
- Most recent prior run id and comparability (`comparable`, `not_comparable`, `no_previous_run`, or `unknown`). Historical results without metadata produce `unknown`; they are not rewritten.
- `expiry_status: no_expiry_policy_defined`. The app does not silently replace or expire stored baselines.

`GET /api/v1/runs/{run_id}/results` exposes this under `benchmark.baseline_metadata`. `src/api/client.ts` describes the response. The existing run snapshot continues pinning the baseline when the run is queued.

## Evidence and limitations

`backend/tests/test_api.py::test_experiment_and_real_run` checks valid source identity, selected baseline, sample count, no-prior-run status, and a second run marked comparable. The full backend and focused suites passed; exact commands and environment are in [P3 test evidence](P3-TEST-EVIDENCE.md).

**Mission-scope verdict:** baseline identification, validity, metadata storage, historical non-replacement, and comparability are locally verified. **Expiry policy remains blocked** until the canonical G16 definition establishes whether and how baselines expire. This item is not presented as complete against an unavailable register.
