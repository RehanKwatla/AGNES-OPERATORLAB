# API contract

Status: Phase 0. The server does not exist yet.
Base URL in development: `http://127.0.0.1:8000`, reached from the Vite app as same-origin `/api` through a proxy.
Content type: `application/json; charset=utf-8` except source upload, which is `text/plain` or JSON `{ "filename", "content" }`.
Auth: none. The server uses the seeded local user. Do not send the Agnes key from the browser.

## Error body

Every non-2xx JSON response:

```json
{
  "error": {
    "code": "invalid_shape",
    "message": "Each dimension must be between 1 and 512.",
    "details": { "rows": 4096, "max": 512 }
  }
}
```

| HTTP | When |
| --- | --- |
| 400 | Malformed JSON. |
| 404 | Unknown id. |
| 409 | A run is already `running` for this experiment, or execute was asked after `reject`. |
| 422 | Validation: shape, density, atol, language, empty source, operator not executable. |
| 502 | Agnes returned an error after retries, or the body could not be parsed. The analysis row is still stored as `failed`. |

Agnes HTTP 429 and 503 are retried twice with backoff (1 s, then 3 s). After that the analysis is `failed` and the client receives 502 with `error.code = "agnes_unavailable"`. The UI shows the failure. It does not fill findings locally.

## Operators

### `GET /api/operators`

Returns the seeded catalog, including non-executable kernels, so landing and the workspace render the same 15 entries.

```json
{
  "operators": [
    {
      "id": "sparse-gemm",
      "name": "Sparse GEMM",
      "category": "Matrix",
      "summary": "Sparse matrix multiplication · CSR",
      "tag": "SPARSE · CSR",
      "symbol": "▤",
      "complexity": "SpGEMM",
      "executable": true
    }
  ]
}
```

### `GET /api/operators/{id}`

404 when the id is not in the catalog. `executable: false` is still 200.

## Projects

### `GET /api/projects?q=&status=all|active|archived&limit=24&offset=0`

`q` matches `name` and `description`, case-insensitive. `status=all` is the default.

```json
{
  "total": 1,
  "limit": 24,
  "offset": 0,
  "projects": [
    {
      "id": "01J...",
      "name": "Linear Algebra Core",
      "description": "",
      "status": "active",
      "experiment_count": 0,
      "last_run_at": null,
      "updated_at": "2026-12-10T00:00:00Z"
    }
  ]
}
```

`experiment_count` and `last_run_at` are SQL aggregates. They are not chosen by card index.

### `POST /api/projects`

```json
{ "name": "Fluid dynamics solver", "description": "" }
```

201 with the project. `name` is required after trim, length 1–120.

### `GET /api/projects/{id}`

### `PATCH /api/projects/{id}`

```json
{ "status": "archived" }
```

Allowed fields: `name`, `description`, `status`.

## Experiments

### `POST /api/experiments`

Creates a `draft`.

```json
{
  "project_id": "01J...",
  "operator_id": "sparse-gemm",
  "name": "Sparse matrix multiply",
  "language": "Python",
  "objective": "Minimize execution time",
  "rows": 128,
  "cols": 128,
  "inner_dim": 128,
  "density": 0.05,
  "seed": 1,
  "dtype": "float64",
  "atol": 1e-6,
  "source": {
    "filename": "sparse_gemm.py",
    "content": "def sparse_gemm(A, B):\n    ..."
  }
}
```

422 `invalid_shape` when any dimension is outside `1..512`.
422 `invalid_density` when `operator_id` is `sparse-gemm` and density is missing or outside `(0, 1]`.
422 `invalid_tolerance` when `atol` is not finite and `> 0`.
422 `unknown_operator` when the id is not in the catalog.

The response is the experiment plus the stored baseline source id. Source content is persisted in `sources`.

### `GET /api/experiments?q=&status=&project_id=&limit=20&offset=0`

`q` matches experiment name, project name, and operator name. This is the history search, including the project match the placeholder already promises.

```json
{
  "total": 1,
  "limit": 20,
  "offset": 0,
  "experiments": [
    {
      "id": "01J...",
      "name": "Sparse matrix multiply",
      "project_id": "01J...",
      "project_name": "Linear Algebra Core",
      "operator_id": "sparse-gemm",
      "operator_name": "Sparse GEMM",
      "status": "verified",
      "verification_status": "pass",
      "speedup": 1.42,
      "updated_at": "2026-12-10T00:00:00Z"
    }
  ]
}
```

`speedup` is a number only when a baseline median, a candidate median, and `verification_status = "pass"` all exist. Otherwise `null`. The client renders null as an em dash. `total` is `COUNT(*)` under the same filter, which is what the pager must use.

### `GET /api/experiments/{id}`

Full record: experiment fields, latest baseline source, latest suggestion source, latest analysis summary, latest decision, latest run per kind, latest verification summary.

### `PUT /api/experiments/{id}/source`

Replaces the baseline source by inserting a new `sources` row (`origin` `upload` or `editor`).

```json
{ "filename": "kernel.py", "content": "...", "origin": "upload" }
```

`content` is required and must be non-empty, at most 200_000 characters. The handler reads the body. A filename without content is 422.

## Analysis (Agnes)

### `POST /api/experiments/{id}/analyze`

Sends the latest baseline source, the operator id, the shape, density, dtype, objective, and atol to `agnes-3.0-flash`. The prompt tells the model to return JSON and forbids it from stating a measured speedup.

Successful suggestion shape the server asks for, and stores only after `json.loads`:

```json
{
  "findings": [
    { "title": "Row accumulator is a Python dict", "detail": "...", "impact": "high" }
  ],
  "proposed_filename": "sparse_gemm_candidate.py",
  "proposed_source": "def sparse_gemm(A, B):\n    ...",
  "assumptions": ["CPU only", "CSR float64"]
}
```

201 when an analysis row was stored, including a failed call:

```json
{
  "analysis": {
    "id": "01J...",
    "status": "succeeded",
    "model": "agnes-3.0-flash",
    "findings": [],
    "assumptions": [],
    "suggestion_source_id": "01J...",
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "list_price_usd_estimate": 0,
    "latency_ms": 0,
    "error_code": null,
    "error_message": null
  }
}
```

On `succeeded`, experiment status becomes `needs_review`. On `failed`, experiment status becomes `failed` and `findings` is `[]`. Proposed source from the model is stored with `origin = "agnes"` and is not executed.

### `GET /api/experiments/{id}/analysis`

Latest analysis, or 404 if analyze has not been called.

## Decisions

### `POST /api/experiments/{id}/decisions`

```json
{ "action": "approve", "note": "" }
```

`action` is `approve`, `reject`, or `revise`.
Requires a succeeded analysis. Otherwise 409.
`approve` sets experiment status to `approved`.
`reject` sets `rejected` and a later `POST /runs` returns 409.
`revise` sets `draft` so the user can change source and analyze again.

### `GET /api/experiments/{id}/decisions`

Oldest first.

## Runs and verification

### `POST /api/experiments/{id}/runs`

Body: `{ "kind": "both" }`. Slice 1 only supports `both`.

Preconditions:

- Latest decision is `approve`.
- Operator `executable` is true. Otherwise 422 `operator_not_executable`.
- Language is `Python`. Otherwise 422 `language_not_executable`.
- No run for this experiment is `running`. Otherwise 409.
- Shape and density still satisfy the slice limits.

The handler then, in order:

1. Builds CSR inputs from the stored seed and density.
2. Times `naive_csr_spgemm` (baseline run row).
3. Times `scipy_csr_spgemm` (candidate run row).
4. Runs the NumPy oracle on the five verification cases against the candidate output.
5. Writes `verifications` and `verification_cases`.
6. Writes activity rows.

The response is the two runs and the verification. Speedup is present only under the rule in the list endpoint.

Run object:

```json
{
  "id": "01J...",
  "kind": "baseline",
  "kernel_id": "naive_csr_spgemm",
  "status": "succeeded",
  "median_seconds": 0.0841,
  "min_seconds": 0.079,
  "sample_seconds": [0.09, 0.084, 0.081, 0.08, 0.079],
  "peak_tracemalloc_bytes": 1048576,
  "timing_method": "perf_counter",
  "memory_method": "tracemalloc",
  "error_code": null
}
```

Verification object:

```json
{
  "id": "01J...",
  "oracle": "numpy.matmul",
  "atol": 1e-6,
  "status": "fail",
  "max_abs_error": 2.1e-6,
  "max_rel_error": 3.6e-7,
  "cases": [
    {
      "name": "Configured random",
      "shape": "128x128x128",
      "abs_error": 2.1e-6,
      "rel_error": 3.6e-7,
      "atol": 1e-6,
      "result": "fail"
    }
  ]
}
```

The numbers above illustrate the fail rule. They are not fixture data to return from the server. A real response contains the errors just computed.

If a kernel raises, or the 30 second budget trips, that run is `failed`, verification status is `error` when the candidate did not produce an output, and `speedup` is null.

### `GET /api/experiments/{id}/runs/{run_id}`

One run. The monitor polls this if the call is later made asynchronous. Slice 1 may finish inside the POST because the size cap keeps the naive kernel small. The response shape is the same either way, so the client does not grow a second protocol.

### `GET /api/experiments/{id}/benchmark`

Reads the latest succeeded baseline and candidate runs. It does not start work and it does not invent a series.

```json
{
  "operator_id": "sparse-gemm",
  "baseline": { "kernel_id": "naive_csr_spgemm", "median_seconds": 0.0841, "peak_tracemalloc_bytes": 1000 },
  "candidate": { "kernel_id": "scipy_csr_spgemm", "median_seconds": 0.012, "peak_tracemalloc_bytes": 800 },
  "speedup": 7.0,
  "verification_status": "pass",
  "points": [
    {
      "label": "128×128×128",
      "baseline_median_seconds": 0.0841,
      "candidate_median_seconds": 0.012,
      "baseline_peak_tracemalloc_bytes": 1000,
      "candidate_peak_tracemalloc_bytes": 800
    }
  ]
}
```

`points` contains only shapes that were actually run for this experiment’s seed family. Slice 1 has one point, the shape on the experiment. The Runtime / Memory toggle switches which pair the existing bars display. A missing measurement is an empty `points` array, and the chart renders empty.

`speedup` is null when verification did not pass.

## Dashboard, activity, settings, health

### `GET /api/dashboard?window=7d|30d|90d`

```json
{
  "window": "30d",
  "active_projects": 0,
  "experiments_run": 0,
  "verification_pass_rate": null,
  "mean_speedup": null,
  "throughput": [
    { "date": "2026-12-10", "passed_runs": 0 }
  ],
  "compared_with_previous_window": {
    "active_projects_delta": null,
    "experiments_run_delta": null,
    "pass_rate_delta": null,
    "mean_speedup_delta": null
  }
}
```

`throughput` is one bucket per day in the window. `passed_runs` counts verifications with `status = pass` whose `created_at` falls on that day. The previous window is the same length immediately before. Deltas are null when the previous window has no rows. The client must not draw an up arrow for null.

`mean_speedup` averages computed speedups of passing verifications in the window. It is null when there are none.

### `GET /api/activity?limit=20`

Newest first, from the activity table.

### `GET /api/usage`

```json
{
  "measured_cpu_seconds": 0,
  "method": "sum of succeeded run sample_seconds"
}
```

This replaces the painted `6820 / 10000` core-hours. The sidebar label becomes measured CPU time. The fraction bar stays hidden until a budget exists; a fake denominator is not introduced.

### `GET /api/settings`

### `PUT /api/settings`

Body is an object of the preference keys in `DATABASE_SCHEMA.md`. Unknown keys are 422. The response is the full preference map after the write. Toggles are keys in this map, not component-local state.

### `GET /api/health`

```json
{
  "status": "ok",
  "database": "ok",
  "agnes_configured": true,
  "version": "1.0.0"
}
```

`agnes_configured` is true when `AGNES_API_KEY` is non-empty. It does not call Agnes. The top-bar status reads this. A missing key is `status: "ok"` and `agnes_configured: false`, and Analyze returns 502 `agnes_unavailable` with a message that the key is missing.

## Client obligations

- Send the workspace fields that today are discarded: operator id, `m`, `k`, `n`, atol, density, seed, and file text.
- Render `null` speedup, null rates, and empty charts as empty. Do not keep the constants behind them.
- Pass `showToast` into history, or stop calling it. The pager uses `offset` and `total`.
- Keep suggestion text visually separate from run and verification blocks. The existing “simulated” banners are replaced by the kernel id and the oracle name once those exist, and stay in place as error text when a call fails.
