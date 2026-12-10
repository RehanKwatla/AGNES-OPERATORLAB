# AGNES OperatorLab architecture

## Current implementation

The running system is a FastAPI service with PostgreSQL and Redis, plus the existing Vite client. Sparse matrix multiplication executes in a restricted subprocess. SciPy CSR multiplication is the trusted reference. Agnes requests, when a server-side `AGNES_API_KEY` is set, use `agnes-2.5-flash` and stay on the server. The sections below are the original Phase 0 plan. Where they mention SQLite or an in-process kernel, the implementation uses PostgreSQL, Redis, RQ, and the subprocess runner in `backend/app/engine/`.

Status: Phase 0. No application code is changed by this document.
Baseline reviewed: commit `503ed47` (video-matched OperatorLab landing page).
Event constraint: [CODERED’26 Track 3, Agnes AI, open challenge 01](https://www.codered26.xyz/tracks/track-3/problems/ps-1), direction 02, operator optimization.

## 1. What the repository is today

The repository is a Vite + React + TypeScript client. It has no router, no hooks module, no global store, no API client, no server, and no database.

| Path | Role |
| --- | --- |
| `index.html` | Mounts `#root`. Title and description only. |
| `src/main.tsx` | `createRoot`, StrictMode, three CSS imports. |
| `src/App.tsx` | Every screen, every constant, and all client state. About 1,850 lines. |
| `src/styles.css` | App shell, projects, operator workspace. Tokens live on `:root`. |
| `src/styles-extra.css` | Analysis, diff, execution, verification, benchmark, history, settings. |
| `src/landing.css` | Landing page only. |
| `vite.config.ts` | React plugin. No proxy, no env prefix. |
| `tsconfig.json` | `strict`, `jsx: react-jsx`, `noEmit`, `moduleResolution: Bundler`, `resolveJsonModule`. |
| `package.json` | Scripts: `dev`, `build`, `preview`. No `typecheck`, `lint`, or `test`. |
| `package-lock.json` | Lockfile v3. Resolved: React 19.3.1, Vite 8.4.2, TypeScript 7.0.2, `@vitejs/plugin-react` 6.3.1, `lucide-react` 0.468.x range. |
| `.gitignore` | `node_modules/`, `dist/`, `*.tsbuildinfo`, `.vite/`. |

`package.json` declares `react`, `react-dom`, `vite`, `typescript`, and `@vitejs/plugin-react` as `"latest"`, and the React type packages as `"*"`. The lockfile is what actually installs. A later install that refreshes the lockfile can move those versions. Phase 0 does not rewrite the lockfile.

Navigation is `useState<Page>` inside `App`. There are no URL routes. Refresh returns to the landing page because the page state is not persisted either.

## 2. Screen inventory and current data source

Every screen below renders. The data source is what the screen reads, which is not the same as a working feature.

| Screen | Component | Current data source | What is actually wired |
| --- | --- | --- | --- |
| Landing | `Landing` | `landingOps` (15 kernels), `demoQueries` | Catalog filter works. Search copies a prompt into local state, then opens the workspace and drops the prompt. `agnes init` is a clipboard string. There is no CLI. |
| Dashboard | `Dashboard`, `Chart`, `Metric` | `projects.length` from `useState`; everything else is constants (`128`, `94.6%`, `2.31×`, `activity`, `experiments`, chart series) | Period `<select>` updates `period` and does not change the series. Chart y labels are `190 - svgY`, not the series values. |
| Projects | `Projects` | `useState<string[]>` of four names | Create prepends a name until refresh. Archived means `name === "Signal Processing"`. Description, experiment count, and last run are `index % 4` into fixed arrays. Search matches the name. The Filters button sets the filter back to All. `⌘K` has no listener. |
| Operator workspace | `OperatorWorkspace` | `operators` (5 kernels), `codeOriginal`, uncontrolled inputs | Operator, language, and objective are React state and are ignored by `startRun`. Rows, columns, `k`, and the tolerance slider are uncontrolled and unread. Upload stores `file.name` only. Source and Diff preview both render `codeOriginal`. Copy source shows a toast and does not write the clipboard. The project chip is not a control. |
| AI analysis | `Analysis` | Three finding objects and two suggestion rows in the component | Copy says the analysis was not sent to a model. That sentence is accurate. Generate optimization calls the same simulated timer. |
| Optimization review | `Optimization`, `CodePane` | `codeOriginal`, `codeOptimized` | Proposed copy does write the clipboard. The added-line class is `i > 1 && i < 6`, not a diff. `codeOptimized` uses `TILE` in `range` and `T` in slices, and `A.rows`, so it is not runnable Python. |
| Execution monitor | `Execution` | `runState` / `runProgress` timer; labels are constants | Any Analyze / Run button sets a 260 ms interval to 100 and then shows EXP-0248, Sparse matrix multiply, Blocked GEMM, `4096³`, and `2.84×`. The interval is not cleared on a second navigation. No process is spawned. |
| Verification center | `Verification` | Five-row array, every result `"PASS"` | Threshold text is `1.0e-6`. The Sparse pattern absolute error is `2.1e-6` and is still PASS. The summary max absolute error is `8.8e-7`, which is not the max of the column. Run test suite only calls `go('Execution Monitor')`. |
| Benchmark lab | `Benchmark` | Constants `842 ms`, `296 ms`, `2.84×`, bar heights `46+i*8` | Runtime / Memory changes the caption. The operator chip is not a control. The note cites `3.12×` at 8192, which is not a bar. |
| Experiment history | `HistoryPage` | Module constant `experiments` (4 rows) plus header constants 128 / 116 / 8 / +18 | Name search and status filter work on those 4 rows. The placeholder says project search; the predicate checks `e.name` only. Pages 2, 3, and Next call `showToast`, which is not in scope, so the click throws `ReferenceError`. Export builds a CSV of the 4 constants and revokes the object URL immediately. |
| Settings | `Settings`, `Toggle` | `defaultValue` on inputs; toggle state local to the mounted tab | Save sets `settingsSaved` and a toast. Leaving a tab unmounts the toggles. Integrations toast. |
| Create-project modal | inline in `App` | `projectName` state | Enter and the primary button prepend a trimmed name. Duplicate names share the React key `p`. |

Shared chrome (sidebar, top bar, toast, footer) is also constant data: Atlas Research, Rehan Khan, Pro plan, 68% of 10,000 core-hours, “All systems operational”, footer `v0.9.4` against `package.json` `1.0.0`.

## 3. Reusable UI to keep

These pieces are the design system. Later work passes them new props. It does not restyle them.

| Piece | Keep for |
| --- | --- |
| CSS tokens on `:root` (`--blue`, `--ink`, `--mono`, `--display`, `--sidebar`) | All screens. DM Sans, DM Mono, Space Mono stay. |
| Shell: `.sidebar`, `.topbar`, `.content-wrap`, `.app-footer`, `.toast`, `.modal` | Navigation and feedback. |
| `PageHeader`, `Button` | Every app page. |
| `Metric`, `.metric-grid` | Dashboard and verification summary, once the value and the delta come from the API. |
| `Chart` | Dashboard throughput, once `values` is a prop. The memory branch inside `Chart` is currently unreachable. |
| `ExperimentTable` | Dashboard and history. Row click must open that experiment, not always the optimization page. |
| `.data-table`, `.status`, `.panel`, `.toolbar`, `.segmented`, `.search-field` | Lists and filters. |
| `CodePane` | Baseline versus suggestion. Line classes must follow a real diff, and the original pane needs its own copy handler. |
| Operator workspace layout (`.operator-layout`, `.code-editor`, `.config-panel`) | The sparse-GEMM form. |
| `Landing` structure and `.lp-*` styles | Marketing entry. Catalog data becomes the shared catalog. |
| `Toggle` | Settings, once the checked value is controlled by the saved preference. |

`App.tsx` stays the screen composition root. Phase 1 adds a client module and a domain catalog. It does not split the file into a new component library.

## 4. Duplicated logic, dead paths, and broken interactions

| Item | Where | Consequence |
| --- | --- | --- |
| Two operator catalogs | `operators` (5) and `landingOps` (15) | Landing can name a kernel the workspace cannot select. Clicking a landing card does not pass the id. |
| Two source strings | `codeOriginal`, `codeOptimized` | Every operator shows the same matmul, including the invalid proposed kernel. |
| Experiment identity | `startRun` always labels EXP-0248 | Configuration, upload, and the landing prompt never reach execution. |
| Project card facts | `i % 4` into four arrays | A newly created project inherits another project’s description and counts. |
| Archive rule | `p === "Signal Processing"` | Status is not a field. |
| History pager | `showToast(...)` inside `HistoryPage` | Runtime crash. `tsc` would report it. `vite build` does not run `tsc`. |
| Verification arithmetic | Sparse pattern `2.1e-6` versus limit `1.0e-6` | The seal says all checks passed. |
| Chart and benchmark controls | `period`, `tab` | Local state only. |
| Settings form | `defaultValue` | Save cannot read the fields. |
| Search | one `search` string, cleared in `go()` | Projects and history share and then wipe the query. History ignores project name. |
| Copy on the original `CodePane` | `onCopy` omitted | The button is inert. |
| `Chart` `variant="memory"` | never passed | Dead branch. |
| Simulated footer copy | several “illustrative” notes | Accurate for this commit. Those notes come off a screen when that screen shows a measured run. |

## 5. Operator definitions that exist in the client

Landing groups and names:

| Group | Names |
| --- | --- |
| Matrix | Blocked GEMM, Sparse GEMM, Batched GEMM |
| Neural | Tiled attention, Flash attention, Layer normalization |
| Signal | Radix-4 FFT, 2D FFT, FIR convolution |
| Vector | Tree reduction, Prefix scan, Dot product |
| Stencil | Stencil 3D, Finite difference, Laplacian 3D |

Workspace select, and only these: Blocked GEMM, Sparse GEMM, Tiled attention, Radix-4 FFT, Tree reduction.

None of the 15 has a parameter schema, a kernel, a reference, or a test. Tags such as `O(n³)` and `CSR` are display strings.

The first executable definition is sparse matrix-matrix product (SpGEMM), CSR × CSR. The other 14 stay in the catalog so the landing page does not lose entries. Their execute path returns a structured “not executable yet” error. It must not fall through to the sparse kernel.

## 6. Dependency and compatibility constraints

Frontend, already installed through the lockfile:

- React 19 and the automatic JSX runtime. New code uses function components and hooks already imported in `App.tsx`. No router and no data library.
- Vite 8 dev server. The API is reached by a dev proxy so the client stays same-origin.
- TypeScript `strict`. New modules must typecheck under the existing `tsconfig.json`.
- `resolveJsonModule` is on, so a checked-in catalog JSON can be imported by the client.
- `lucide-react` is the only icon set. Do not add another.

Backend, not present, chosen to match the numerical work rather than the UI runtime:

- Python 3.11 or newer. The scientific stack is NumPy and SciPy. A Node API would still have to shell out to Python to multiply sparse matrices, which adds a process boundary without removing one.
- FastAPI and Uvicorn. One process owns HTTP, SQLite, the kernels, and the Agnes call.
- SQLite through the standard-library `sqlite3` module, WAL mode, one file under `data/`. A second database server is not justified for a single local workspace.
- Agnes over HTTPS from the server only. The documented text model for this event is `agnes-3.0-flash` at `POST https://apihub.agnes-ai.com/v1/chat/completions` ([model page](https://agnes-ai.com/en/docs/agnes-30-flash)). The brief lists Agnes 2.5 Flash and 3.0 Flash; 3.0 Flash is the one this plan calls. The key is `AGNES_API_KEY`. It is never read by Vite.

Explicitly out of the dependency set: Postgres, Redis, Celery, Prisma, an ORM, a second frontend framework, a component kit, and a GPU runtime. CPU-scale timing is what the brief accepts.

## 7. Target runtime

```
browser (existing Vite app)
    |  fetch /api  (dev: Vite proxy to :8000)
    v
FastAPI
    |-- SQLite (data/operatorlab.sqlite)
    |-- kernel runner (in-process, repo kernels only in slice 1)
    |       naive CSR SpGEMM     timed baseline
    |       SciPy CSR matmul     timed candidate
    |       NumPy matmul         verification oracle, not timed as either kernel
    |-- Agnes client (server-side)
            proposal + findings stored as a suggestion
            HTTP 429/503 -> bounded retry, then a failed analysis row
```

One local user and one workspace are seeded so the existing “Rehan Khan / Atlas Research” chrome still has a row to read. This is a local workspace record, not authentication. There is no password. Putting a real multi-user backend behind this shell requires an auth design that this phase does not include.

### Trust boundary

Three outputs stay distinct in storage and in the UI:

| Output | Producer | May be shown as a measurement |
| --- | --- | --- |
| Analysis findings and proposed source | `agnes-3.0-flash` | No. Label: suggestion. |
| Runtime and memory | `time.perf_counter` and `tracemalloc` around a repo kernel | Yes, with the kernel id and the method name. |
| Pass or fail | NumPy oracle versus the candidate, compared with the stored absolute tolerance | Yes. A case above tolerance is `fail`. |

Slice 1 does not execute model-written Python. The current proposed snippet is already invalid, and an unrestricted `exec` of model output is not a verification strategy. The suggestion is stored, diffed, and approved or rejected. Approval records the human decision. The timed candidate in slice 1 is the audited SciPy CSR kernel, and the UI names that kernel. A later slice can add a subprocess runner for an approved draft; that runner is not part of the first implementation, and it is not described as a secure sandbox.

Agnes failure is a stored state (`status: failed`, HTTP status, message). The client shows that state. It does not substitute the three hardcoded findings.

### Sparse GEMM contract (the first slice)

Operation: `C = A @ B` with `A` shape `(m, k)`, `B` shape `(k, n)`, CSR, `float64`.

Inputs that define a reproducible case:

- `m`, `k`, `n` integers in `1..512`. The workspace default of 4096 is rejected with `invalid_shape`. The server does not silently shrink it and then report a 4096 result.
- `density` in `(0, 1]`.
- `seed` as an unsigned 32-bit integer.
- `atol` as a positive float. The existing slider stops (`1e-2` through `1e-10`) map onto this value and the label shows the value that will be sent.

Generator: `numpy.random.Generator(numpy.random.PCG64(seed))`. The same seed rebuilds the same CSR. Matrices are generated outside the timer.

Kernels:

1. Baseline `naive_csr_spgemm`. Gustavson row accumulation in Python: for each nonzero `A[i, j]`, scatter `A[i, j] * B[j, :]` into an accumulator for row `i`. This is the initial implementation the comparison is against.
2. Candidate `scipy_csr_spgemm`. `scipy.sparse.csr_matrix` multiply on those same CSR arrays.
3. Oracle `numpy.matmul` on the dense forms of A and B. The oracle is not the baseline and not the candidate, so a shared bug in one kernel cannot certify itself.

Verification cases, all generated from the experiment seed, all checked:

| Case | Matrix pair |
| --- | --- |
| Diagonal pattern | Sparse diagonal `(m, k)` times the random `B` |
| Configured random | Random CSR at the requested density |
| Sparser draw | Density `min(density, 0.01)` |
| Single nonzero | One nonzero in A and one in B |
| Near-zero scale | Configured random values multiplied by `1e-8` |

For each case, `abs_error = max(abs(C_candidate - C_oracle))` and `rel_error = max(abs(C_candidate - C_oracle) / maximum(abs(C_oracle), 1e-15))`. Result is `pass` only when `abs_error <= atol`. Otherwise `fail`. The verification row is `pass` only when every case is `pass`. This is the regression the current Sparse pattern row violates.

Timing, per kernel, same matrices as the configured-random case:

- One untimed warmup.
- Five samples.
- `time.perf_counter` around the multiply only.
- Report `min`, `median`, and the five samples.
- `tracemalloc` peak bytes around the multiply. The field is named `peak_tracemalloc_bytes` and `memory_method` is `tracemalloc`. It is not reported as resident set size and not as core-hours.
- If warmup or a sample exceeds 30 seconds, the run is `failed` with `time_budget_exceeded` and no speedup is stored.

Speedup is computed when both medians exist and the verification status is `pass`: `baseline_median_seconds / candidate_median_seconds`. A failed verification stores no speedup. A speedup below 1 is displayed below 1.

### What the client sends

The operator workspace becomes the writer of one experiment row: project id, operator id, language, objective, `m`, `k`, `n`, density, seed, dtype, atol, and the baseline source bytes (typed later, or read from the uploaded file with `File.text()`). Analyze, run, verify, and decide all target that experiment id. The execution monitor polls that run. History, dashboard, and benchmark read the same rows.

Landing catalog, workspace select, and `GET /api/operators` all come from one checked-in JSON file, `shared/operators.json`.

## 8. Request path for the slice

```
create project
  -> create experiment (sparse-gemm, shape, seed, atol, baseline source)
  -> POST analyze
       Agnes returns findings + proposed source, or a stored failure
  -> user approves or rejects the suggestion
  -> POST run (only if the decision is approve)
       baseline kernel timed
       scipy candidate timed
       numpy oracle decides pass/fail
  -> history, dashboard, and benchmark read those rows
```

Reject stores the decision and does not start a run. A second run while one is `running` for the same experiment is `409`.

## 9. Repository layout this architecture adds

Application code is not created in Phase 0. The layout the implementation phase uses:

```
shared/operators.json
server/requirements.txt
server/app/main.py
server/app/db.py
server/app/schema.sql
server/app/agnes.py
server/app/api.py
server/app/kernels/sparse_gemm.py
server/app/engine.py
server/tests/test_sparse_gemm.py
server/tests/test_verify.py
src/api/client.ts
src/domain/operators.ts
data/                         (gitignored sqlite file)
.env.example
```

`src/App.tsx`, `vite.config.ts`, `package.json`, and `.gitignore` are edited in place. CSS files are left as they are unless a measured-state label needs a class that already exists.
