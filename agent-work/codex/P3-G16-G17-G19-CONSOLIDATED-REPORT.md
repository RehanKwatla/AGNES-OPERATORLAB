# AGNES P3 — G16, G17 and G19 Consolidated Report

## Mission and specification status

This report combines benchmark baseline framing (G16), environmental noise and reliability (G17), batch-level token telemetry (G19), test evidence, and the defect/blocker register.

- Frozen P2 baseline: `e546bbc690e2e2da0104330857c93776473a8ff4`
- Isolated branch/worktree: `p3-g16-g17-g19`, `C:\Users\Rehan\AppData\Local\Temp\agnes-p3-mission2`
- Implementation commit: `0ec35cf2ba34e9db747b3706d94872a14fbf5391`
- Reports commit at consolidation start: `8155f3522f67111c93a7c55393c26f5c9af36ead`

Canonical G16/G17/G19 register definitions were not found in the available repository. Implemented behavior and policies below follow the supplied mission text as a **provisional interpretation**. They are not an assertion that unavailable canonical acceptance criteria have been met.

## G16 — Benchmark baseline framing

`BenchmarkResult` now stores nullable `baseline_metadata` and `reliability` JSONB fields. Each new benchmark can explain:

- The baseline source id and SHA-256 pinned when the run was queued, its selection reason, and whether the id/hash used by the worker matches the run snapshot (`valid`, `missing`, or `hash_mismatch`).
- Baseline source creation time and age, excluded warmup calls, and raw baseline sample count.
- Stable workload and execution-environment fingerprints.
- Whether the latest prior benchmark is comparable (`comparable`, `not_comparable`, `no_previous_run`, or `unknown`) and its run id.

`GET /api/v1/runs/{run_id}/results` exposes this as `benchmark.baseline_metadata`; `src/api/client.ts` has matching types. Historical runs with no new metadata remain untouched and report `unknown` when their prior comparison cannot be established.

There is no canonical expiry policy. The API states `expiry_status: no_expiry_policy_defined`; the implementation neither silently replaces nor automatically expires historical baselines. Baseline identity, validity and comparison are locally verified. **Expiry policy remains blocked pending the canonical G16 definition.**

## G17 — Environmental noise and reliability

When readable, the trusted runner records 1/5/15 minute host load averages, host CPU count and effective CPU affinity count, `/proc/meminfo` available/total memory, `/proc/loadavg` runnable/total process counts, and CPU 0 scaling frequency. Each optional observation has a nullable value and an observation status. Thermal readings are not captured. Host-visible values are not per-job cgroup accounting.

`benchmark.reliability` exposes classification, sample counts, dispersion, thresholds, observed signals, and comparability. Existing raw samples remain stored and visible. Provisional classification uses the existing documented `UNSTABLE_CV = 0.5`, where CV is sample standard deviation divided by median. Fewer than three samples on either side yields `insufficient_data` unless an adverse observed signal makes the status `noisy`. High dispersion, host load above one per effective CPU, or observed host memory availability below five percent yields `noisy`; otherwise adequate low-dispersion samples yield `stable`.

Reliability remains advisory. It does not change measurement provenance, correctness, speedup, ranking, or raw samples. These thresholds are provisional and host-level measurements do not prove job-specific pressure or thermal stability.

## G19 — Batch-level token telemetry

Migration `0004_p3_telemetry` adds `provider_request_usage`, one row per represented request. It stores batch id, a unique request index within the batch, provider hostname (without URL credentials), model, provider response id, associated candidate ids, request/usage status, provider-reported input/output/total/cached counts, retry count, and sanitized error code. `(batch_id, request_index)` is unique. Batch deletion cascades; historical records otherwise persist.

Usage parsing accepts only nonnegative integer counts; missing counts remain null. `GET /api/v1/candidates/batches/{batch_id}` exposes aggregate status/totals, failed and missing-usage counts, per-request data, and per-candidate associations.

- Multi-choice response counts remain on the provider request. Each linked candidate is marked `shared_request` with null candidate counts; no shared tokens are allocated arbitrarily.
- Single-choice request counts can be associated to that candidate.
- Batch totals are emitted only when every represented request provides the corresponding field and no request has failed or unknown retry usage. `total_tokens` is aggregated only from provider-reported total counts; input/output counts are not relabeled as a provider total.
- Retries are represented once per logical request. Only usage from the final provider response is stored. If retries occurred, usage is partial because failed retry usage may be unknown; retry attempts are not double-counted.
- Unsupported-`n` probes, failed fallback requests and fatal attempted provider failures are represented without fabricated counts. Missing API configuration does not create a fictitious request.
- Prompt content and API keys are not persisted. Cost estimates are omitted because pricing is not configured.

## Verification evidence

### Environment

Backend tests used Docker image `agnes-p3-mission2:work` (Python 3.12 slim) with the P3 worktree bind-mounted at `/app`, disposable PostgreSQL 16 Alpine and Redis 7 containers, and `SANDBOX_OS_ISOLATION=required`, `SANDBOX_SERVICE_ROLE=combined`, `ENVIRONMENT=production`. These were local disposable services; no production database or deployment was touched.

Frontend dependencies were present except for the declared `@types/react-dom`. Version `19.3.0` was installed locally using `--no-save --no-package-lock`; package manifests were unchanged.

### Full backend regression

**296 passed in 187.15s.**

```powershell
docker run --rm --network container:agnes-p3-mission2-db --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e SANDBOX_OS_ISOLATION=required -e SANDBOX_SERVICE_ROLE=combined -e ENVIRONMENT=production -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python agnes-p3-mission2:work -m pytest -p no:cacheprovider -o addopts='' -q
```

### Focused P3 and P2 trusted-measurement regression

**110 passed in 44.52s.** This set includes run API baseline metadata/comparability, noise classifications, persisted batch usage, shared candidate association, missing usage, retry and unsupported-request accounting, and T-6 trusted-measurement tests.

```powershell
docker run --rm --network container:agnes-p3-mission2-db --mount "type=bind,source=$PWD,target=/app" --workdir /app -e PYTHONPATH=/app -e SANDBOX_OS_ISOLATION=required -e SANDBOX_SERVICE_ROLE=combined -e ENVIRONMENT=production -e PYTHONDONTWRITEBYTECODE=1 --entrypoint python agnes-p3-mission2:work -m pytest -p no:cacheprovider -o addopts='' -q tests/test_api.py tests/test_candidate_api_and_jobs.py tests/test_candidate_generation.py tests/test_nucleus_sampling_audit.py tests/test_phase5_reliability_security.py tests/test_ns1_ns2_nucleus_track.py tests/test_t6_trusted_measurements.py tests/test_p3_reliability.py
```

A focused API rerun after adding explicit candidate-level shared usage markers also passed **12 tests in 24.65s**.

### PostgreSQL migration round-trip

Both commands exited 0 on disposable database `operatorlab_test`; upgrade reached `0004_p3_telemetry`.

```powershell
docker run --rm --network container:agnes-p3-mission2-db -e DATABASE_URL=postgresql+psycopg://operatorlab:operatorlab@localhost:5432/operatorlab_test -e JWT_SECRET=test-secret-at-least-32-characters --entrypoint alembic agnes-p3-mission2:work -c /app/alembic.ini downgrade base
docker run --rm --network container:agnes-p3-mission2-db -e DATABASE_URL=postgresql+psycopg://operatorlab:operatorlab@localhost:5432/operatorlab_test -e JWT_SECRET=test-secret-at-least-32-characters --entrypoint alembic agnes-p3-mission2:work -c /app/alembic.ini upgrade head
```

The first migration attempt found that its initial revision id exceeded the existing `version_num VARCHAR(32)`. The id was shortened to `0004_p3_telemetry`; the round-trip and full backend tests then passed.

### Frontend API contract checks

```powershell
npm run typecheck
npm run build
node --experimental-strip-types --test nucleus.test.ts p1-remediation.test.ts measurement-trust.test.ts
```

Typecheck and build passed; **28 frontend tests passed, 0 failed**. The run view now tolerates withheld null sample arrays.

## Defect and blocker register

| Item | Verdict | Evidence or blocker |
| --- | --- | --- |
| G16 baseline identity, selection, validity and comparison | VERIFIED locally | Run API checks the pinned source id/hash, metadata and comparison across successive runs. |
| G16 baseline expiry policy | BLOCKED | Canonical expiry definition is missing; no expiry behavior was invented. |
| G17 environment observations | VERIFIED locally for available signals | Nullable host observations are recorded; no per-job cgroup or thermal guarantee is claimed. |
| G17 reliability classification | IMPLEMENTED BUT UNVERIFIED against canonical criteria | Unit tests pass under provisional thresholds; canonical G17 criteria are absent. |
| G19 request and batch usage accounting | VERIFIED locally with mocked provider | Counts and associations persist; missing counts remain null; multi-choice usage stays request-scoped. |
| G19 live provider behavior | IMPLEMENTED BUT UNVERIFIED | All provider responses were mocked; no live provider was contacted. |
| G19 retry-attempt usage | BLOCKED where provider does not report it | Final response usage is recorded once; usage from failed retries remains unknown and batch totals are suppressed. |
| Canonical P3 definitions | BLOCKED | G16/G17/G19 register definitions were not found. |
| Independent Trae review | PENDING | Trae has not independently tested the exact implementation SHA `0ec35cf2ba34e9db747b3706d94872a14fbf5391`. |
| Production readiness | NOT CLAIMED | Local evidence does not establish production behavior or acceptance. |

## Final status

The requested local implementation, API/data contracts, reports and regression evidence are present. G16/G17/G19 acceptance remains provisional until canonical definitions and independent Trae evidence are supplied. No push, merge, deployment, release tag, or production database modification occurred.
