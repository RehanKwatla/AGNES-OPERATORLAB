# Implementation plan

Status: Phase 0. This document is the plan. Implementation of the server and the client wiring starts only after this plan is accepted.

Event: CODERED’26 Track 3, operator optimization. The user is a numerical engineer. The task is sparse matrix-matrix multiplication. The measured outcome is runtime of an audited candidate against a named naive baseline on the same CSR inputs, accepted only when an independent NumPy check is within the stored absolute tolerance. Agnes 3.0 Flash proposes the analysis and the candidate source. It does not grade its own arithmetic.

## 1. First vertical slice

**Sparse matrix multiplication optimization.**

One path, one operator id (`sparse-gemm`), one dtype (`float64`), dimensions `1..512`, density in `(0, 1]`.

| Step | Actor | Stored result |
| --- | --- | --- |
| Create a project | Engineer, existing modal | `projects` row |
| Configure Sparse GEMM, shape, density, seed, tolerance, baseline source | Existing workspace | `experiments` row + baseline `sources` row |
| Analyze | `agnes-3.0-flash` on the server | `analyses` row. On success, suggestion `sources` row. On failure, the error |
| Inspect the suggestion | Existing optimization layout | No new measurement |
| Approve, reject, or revise | New decision actions on that layout | `decisions` row |
| Run, only after approve | Repo kernels | Baseline run, candidate run, verification, cases |
| Read history, dashboard, benchmark | Existing screens | Queries, not constants |

The timed candidate is `scipy_csr_spgemm`. The timed baseline is `naive_csr_spgemm`. The oracle is `numpy.matmul` and is not timed as either kernel. Agnes’s proposed file is the suggestion the engineer accepts or rejects. Slice 1 never executes that file. That split is the difference between a generated suggestion and a validated result, which the brief requires.

Legal shape default for the demo case: `m = k = n = 128`, `density = 0.05`, `seed = 1`, `atol = 1e-6`. The UI may show those as the sparse-gemm defaults. The current 4096 defaults are sent only if the user types them, and the API rejects them.

Out of slice 1, on purpose:

- Executing model-written or user-written Python.
- Kernels for the other 14 catalog operators.
- GPU timing, CUDA, multi-user auth, a CLI named `agnes`.
- Seeding the fake 128 experiments so the dashboard looks busy.

## 2. Numerical protocol the tests lock

Implemented in `server/app/kernels/sparse_gemm.py` and `server/app/engine.py`.

1. Build A `(m, k)` and B `(k, n)` as CSR with `numpy.random.Generator(numpy.random.PCG64(seed))`. Draw index positions, then nonzero `float64` values. Generation is outside the timer.
2. Baseline: Gustavson accumulation in Python over those CSR arrays. Each row of A scales and scatters the matching rows of B into a row accumulator, then the accumulator is written as CSR.
3. Candidate: construct `scipy.sparse.csr_matrix` from the same `indptr`, `indices`, and `data`, and multiply.
4. Oracle: `numpy.matmul(A.toarray(), B.toarray())` using a conversion that does not call either timed kernel’s multiply routine.
5. Cases listed in `docs/ARCHITECTURE.md`, each with its own seed offset so they differ and remain reproducible.
6. `abs_error = max(abs(candidate - oracle))`. `pass` iff `abs_error <= atol`. Verification `pass` iff every case passes.
7. Timing: 1 warmup, 5 samples, `time.perf_counter` around the multiply, store all five, median for the headline. `tracemalloc` peak around the same region. Budget 30 seconds. Exceeding it stores `failed` / `time_budget_exceeded`.
8. Speedup = `baseline_median / candidate_median` only when both runs succeeded and verification is `pass`. Otherwise the API field is `null`.

Pytest files:

- `test_verify.py`: a synthetic absolute error above `atol` returns `fail`; one below returns `pass`; the verification status is `fail` if any case fails; speedup helper returns `None` when verification failed.
- `test_sparse_gemm.py`: same seed rebuilds identical CSR; naive output and SciPy output each match NumPy within `1e-8` on a `16×16×16` density `0.1` case; the timer does not include matrix generation (assert by checking that sample time is the multiply, via a stub clock if needed).

These tests use computed arrays. They do not snapshot the old UI numbers.

## 3. Agnes call

Module: `server/app/agnes.py`.

- Endpoint: `POST https://apihub.agnes-ai.com/v1/chat/completions`.
- Model: `agnes-3.0-flash`.
- Header: `Authorization: Bearer <AGNES_API_KEY>` from the environment. `.env` is gitignored. `.env.example` contains the variable name and an empty value.
- Timeout: 60 seconds.
- Retries: two, on HTTP 429 and 503, backoff 1 s then 3 s. Then store `failed`.
- Request: system message plus the baseline source and the workload. The system message requires a single JSON object with `findings`, `proposed_source`, `proposed_filename`, and `assumptions`, and states that the model has not measured runtime.
- `temperature`: `0` for this call, so a retry is less noisy. The stored raw body is still the evidence.
- Usage tokens are stored. `list_price_usd_estimate = prompt_tokens / 1e6 * 0.05 + completion_tokens / 1e6 * 0.15`, from the published list price on the model page. The UI calls it a list-price estimate.
- Unparseable content stores `failed` / `agnes_unparseable` and keeps `raw_response_json`. No local stand-in findings.

The client never imports this module and never sees the key. Vite’s env prefix is not used for it.

## 4. Frontend changes, bounded

`src/App.tsx` stays the composition root. Visual structure, class names, and CSS stay.

Edits inside it:

- Replace module constants `landingOps`, `operators`, `experiments`, `activity`, `codeOriginal`, and `codeOptimized` with data from `src/api/client.ts` and `shared/operators.json`.
- Give `HistoryPage` a toast prop, or delete the pager’s `showToast` calls when the pager calls the API.
- Hold the selected project id and experiment id in `App` state so a run on one screen is the run on the next.
- Read uploaded files with `File.text()`.
- Control the dimension inputs, density, seed, and tolerance, and display the atol that will be posted.
- Point `Chart` at a `values` prop. Point `ExperimentTable` at API rows and pass the clicked experiment id.
- Point `Metric` deltas at the dashboard payload. Null delta: no arrow.
- Add approve, reject, and revise actions to the existing optimization header. They are the decision API.
- Bind the execution monitor, verification table, and benchmark bars to the latest run and verification for the open experiment.
- Keep every landing section and every app page reachable.

New client files:

- `src/api/client.ts` — `fetch` wrappers for the contract. One error type matching `{ error: { code, message, details } }`.
- `src/domain/operators.ts` — re-exports `shared/operators.json` and the id type. Landing and the workspace both use it, and the server seeds from the same file.

`vite.config.ts` gains a proxy from `/api` to `http://127.0.0.1:8000`.

`package.json` gains `"typecheck": "tsc --noEmit"`. No new npm dependency.

## 5. Files to modify

| File | Change |
| --- | --- |
| `src/App.tsx` | Wire the existing screens to the API. Fix the history crash, the catalog split, upload, charts, settings, search, and the verification/benchmark bindings. |
| `vite.config.ts` | Dev proxy `/api`. |
| `package.json` | `typecheck` script only. |
| `.gitignore` | `data/`, `.env`, `__pycache__/`, `.pytest_cache/`, `server/.venv/`. |

CSS files are not on this list.

## 6. Files to create

| File | Purpose |
| --- | --- |
| `shared/operators.json` | The 15 kernels. `sparse-gemm` marked executable. |
| `server/requirements.txt` | Pinned `fastapi`, `uvicorn`, `numpy`, `scipy`, `httpx`, `pytest`. |
| `server/app/main.py` | FastAPI app, CORS limited to the Vite origin, lifespan opens the database. |
| `server/app/db.py` | Connection, pragmas, apply `schema.sql` when `user_version` is 0, seed. |
| `server/app/schema.sql` | The schema in `docs/DATABASE_SCHEMA.md`. |
| `server/app/agnes.py` | Chat Completions client and JSON parse. |
| `server/app/api.py` | Routes in `docs/API_CONTRACT.md`. Split only if this file passes roughly 400 lines. |
| `server/app/kernels/sparse_gemm.py` | CSR generation, naive Gustavson, SciPy multiply, NumPy oracle. |
| `server/app/engine.py` | Samples, budget, verification cases, speedup rule. |
| `server/tests/test_verify.py` | Pass/fail rule and null speedup. |
| `server/tests/test_sparse_gemm.py` | Seed stability and agreement with NumPy. |
| `server/tests/test_api.py` | Project survives a new connection; 4096 is 422; history `total`; analyze failure when the key is missing (monkeypatched). |
| `src/api/client.ts` | Browser client. |
| `src/domain/operators.ts` | Catalog import. |
| `.env.example` | `AGNES_API_KEY=` |

`README.md` is required by the event before submission (where Agnes is called, which model, how to run). Write it after the slice runs, not in Phase 0, so it describes commands that exist.

## 7. Dependencies to install

Python, into `server/.venv`, from `server/requirements.txt`. Versions are pinned at install time to the current stable releases that support Python 3.11. They are not `"latest"` floating specifiers.

| Package | Why it is required |
| --- | --- |
| fastapi | HTTP layer for the contract. |
| uvicorn | Process that Vite proxies to. |
| numpy | Generator, dense oracle, `float64`. |
| scipy | `scipy.sparse.csr_matrix` candidate kernel. |
| httpx | Agnes POST and FastAPI’s test client. |
| pytest | The pass/fail regression. |

No npm packages. The client uses `fetch`.

System requirement: Python 3.11+. No database server, no Redis, no GPU.

## 8. Implementation order

Do the steps in order. Do not start step *n+1* by hardcoding the payload step *n* is supposed to compute.

1. **Schema and process.** `schema.sql`, `db.py`, `GET /api/health`, seed user, workspace, and operators. Confirm a second process open sees the same file.
2. **Catalog.** `shared/operators.json`. Landing and workspace read it. Selecting a landing card sets the workspace operator id.
3. **Projects.** Create, list, archive. Reload the browser and see the row. Card aggregates are zeros until experiments exist.
4. **Experiments and source.** POST with shape and source. Reject 4096. Upload path stores file text. Editor path stores edits.
5. **Engine and pytest, before any UI timing.** Naive, SciPy, and NumPy agree on the small case. The above-tolerance case fails. Speedup helper returns null on fail.
6. **Runs.** `POST /runs` after a temporary approve bypass is not allowed. Decisions exist first in the API even if the button is wired in the next step. Then wire the monitor, verification table, and benchmark to the JSON. Delete the constant series.
7. **Agnes.** Analyze with the key, and analyze with the key removed. Both paths leave a row. The suggestion pane shows model text. Run rows still name `naive_csr_spgemm` and `scipy_csr_spgemm`.
8. **Decisions in the UI.** Approve enables run. Reject returns 409 from run. Revise returns the experiment to draft.
9. **Read models.** History pagination, dashboard window, activity, settings round-trip, usage seconds, health in the top bar.
10. **Pipeline.** `npm run typecheck` and `pytest` from a single documented command. Fix the history `showToast` error as part of step 9 if it was not already gone; `typecheck` is the gate.
11. **README** for the event: model id, server-side key, the 128³ demo command, the 4096 rejection, and the statement that suggestion source is not the timed kernel.

## 9. Acceptance for the slice

- The ten product actions in the phase brief exist for sparse GEMM: create project, configure operator, upload or edit source, analyze with Agnes, generate a stored candidate suggestion, execute baseline and candidate, verify independently, benchmark with measured samples, compare those samples, approve or reject, and reload history.
- A reviewer can recompute the median from `sample_seconds` and the pass bit from `abs_error` and `atol`.
- An Agnes outage leaves a failed analysis and does not invent bottlenecks.
- `npm run typecheck` and `pytest` exit 0.

## 10. What this phase did not do

No server package, no schema file, no edit to `src/App.tsx`, and no new dependency was installed. The next action is step 1 of the order above, after this plan is accepted.
