# Audit remediation

Status: Phase 0 map from the commit `503ed47` findings to a specific fix. No application code is changed here.

Each row names the current behavior, the remediation, and the slice in which it lands. Slice 1 is sparse GEMM end to end. Later means a subsequent slice that this plan does not start.

| Finding | Current behavior | Remediation | Slice |
| --- | --- | --- | --- |
| No database | All facts are constants or `useState` | SQLite file, schema in `docs/DATABASE_SCHEMA.md`, opened by the API process | 1 |
| Projects disappear on refresh | `projects` is a string array | `POST/GET /api/projects`. Card description, count, and last run come from columns and aggregates | 1 |
| Operator catalogs disagree | 15 names on the landing page, 5 in the workspace | `shared/operators.json` seeds the database and is imported by the client. Both screens list the same 15. Only `sparse-gemm` is executable | 1 |
| Workload settings never reach execution | Selects are stored, dimensions and the slider are not, `startRun` ignores all of them | Create-experiment body carries operator, language, objective, `m`, `k`, `n`, density, seed, atol. Runs copy those values onto the run row | 1 |
| Upload keeps the filename | `File` object is not read | `file.text()` then `PUT /api/experiments/{id}/source`. Empty content is 422 | 1 |
| Editor is not editable and both tabs show the original | `codeOriginal` rendered twice | Baseline tab shows the stored baseline. Diff tab shows baseline versus the Agnes suggestion. The editor writes the baseline source | 1 |
| Proposed kernel is invalid Python (`TILE` versus `T`) | Hardcoded `codeOptimized` | That string is removed. The suggestion pane shows Agnes output or an empty state. Slice 1 does not execute it | 1 |
| Verification is hardcoded and can PASS above the limit | Sparse pattern `2.1e-6` marked PASS against `1.0e-6`; summary max abs is `8.8e-7` | Cases are computed. `pass` iff `abs_error <= atol`. Summary max is the max of the stored case errors. Pytest covers a value above the limit | 1 |
| Benchmarks are constants (`842`, `296`, `2.84×`, `3.12×`) | Bars and captions ignore the toggle | `GET /api/experiments/{id}/benchmark` returns measured medians and tracemalloc peaks only. The toggle chooses which measured pair to draw. No point is synthesized for 8192 | 1 |
| History is four rows labeled 128, and pages 2–3 crash | `showToast` is not in scope in `HistoryPage` | List endpoint `total` drives the pager. `showToast` is passed in or removed. Counts in the header are aggregates of stored rows. `116 + 8 = 124` style constants are deleted | 1 |
| Dashboard chart ignores the period and mislabels the axis | Series and `190 - y` labels are inside `Chart` | `Chart` takes `values`. The period requests `window=7d\|30d\|90d`. Y labels are the data scale | 1 |
| Settings are not saved | `defaultValue`, save flag, toggles reset on tab change | `GET/PUT /api/settings`. Inputs are controlled. Toggles are preference keys | 1 |
| Search is incomplete | History matches the name only; `⌘K` is decorative; `go()` clears the query | `q` matches experiment, project, and operator. The `⌘K` hint is removed until a listener exists. Navigation does not clear a query that belongs to another page; each page keeps its own query string in component state | 1 |
| No Agnes integration | Analysis copy says no model was called | Server calls `agnes-3.0-flash`. Failures persist. Findings render only from `findings_json` | 1 |
| No execution engine | `setInterval` to 100 percent | In-process naive CSR baseline, SciPy CSR candidate, NumPy oracle. Timer UI follows run status | 1 |
| No typecheck or test script | `vite build` skips `tsc` | `npm run typecheck` is `tsc --noEmit`. `pytest` covers the oracle rule, the seed, and the speedup-null rule | 1 |
| Copy source claims success | Toast only | Clipboard write of the stored baseline, with the existing failure toast on rejection | 1 |
| Original code pane copy is inert | `onCopy` omitted | Pass a copy handler | 1 |
| Landing prompt is discarded | `submit` flashes and calls `onWorkspace` | The prompt is kept and sent as the experiment name or the analyze note. It does not by itself choose an operator | 1 |
| Landing operator click does not select the kernel | `onWorkspace()` with no argument | Pass the operator id into the workspace select | 1 |
| Create-project allows duplicate React keys | `key={p}` | Key is `project.id` | 1 |
| Filters button resets to All | `setFilter('All')` | Remove the button until a real extra filter exists. Active / Archived already exist | 1 |
| Project overflow opens Settings | `go('Settings')` | Opens archive / rename for that project id | 1 |
| Execution label is always EXP-0248 Sparse / Blocked GEMM | Constants in `Execution` | Bind name, operator, and shape from the experiment row | 1 |
| Quota is 68% of 10,000 core-hours | CSS width and static copy | `GET /api/usage` measured CPU seconds. The core-hour fraction is removed | 1 |
| “All systems operational” | Static node | `GET /api/health`. Missing Agnes key is a visible not-configured state | 1 |
| Version skew `0.9.4` versus `1.0.0` | Footer literal | Footer reads the package version | 1 |
| Docs, help, notifications, `agnes init`, git and cluster buttons | Toasts or a marketing anchor | Leave the controls. Point them at a stored failure or hide the ones that promise a product that slice 1 does not have (CLI, git provider, external cluster). Do not add a fake documentation body | 1 for the false promises that sit on the workflow; later for a real docs page |
| CSV export of history | Exports the 4 constants, unquoted, URL revoked immediately | Export the current page’s API rows, quote fields, revoke the object URL on a timer. Formula-prefix cells are prefixed with a quote | 1 |
| Metric arrow is always upward, caption always “vs last month” | `Metric` hardcodes both | Pass delta sign. Null delta renders no arrow and no caption | 1 |
| Diff highlight is a line-index range | `i > 1 && i < 6` | Mark lines from a real line diff of the two stored sources. If the suggestion is absent, the diff pane says so | 1 |
| Bell shows an unread dot and then says you are caught up | Static `<i>` | Dot renders only when a failed analysis or failed run is unread. Otherwise no dot | later |
| Workspace switcher returns to the landing page | `setPage('Landing')` | Leave it as “back to landing” and remove the chevron that implies a switcher, or keep the chevron only after a second workspace exists | 1, copy only |
| No human approve / reject | The review screen has no decision control | Approve, reject, and revise call `POST /decisions`. Reject blocks `POST /runs` | 1 |
| Generated code would be executed if someone naively `exec`s the suggestion | No executor yet, so this is a future footgun | Slice 1 runner accepts only `naive_csr_spgemm` and `scipy_csr_spgemm`. Model source is stored and displayed | 1, and kept as a constraint |
| Dependencies float on `latest` | `package.json` ranges | Do not churn the lockfile in the same change as the engine. A follow-up pins the already-resolved versions and adds nothing new to the client | later |
| No auth | Identity is a string in the sidebar | Seeded local user. Documented as a local workspace. Auth is a separate design if this shell ever leaves one machine | later |
| Other 14 operators have no kernel | Display only | Catalog stays. Execute returns 422 `operator_not_executable` | 1, kernels later |
| Arbitrary-code sandbox | Not present | Not in slice 1. A subprocess with a timeout is a later experiment, described as a local runner, not as a security boundary | later |

## Checks that define “fixed”

A finding is fixed only when the check passes. A rendered screen is not the check.

1. Restart the API process and reload the browser. The project created before the restart is still in `GET /api/projects`.
2. Upload a file whose text differs from the builtin baseline. `GET` the experiment and find that text in `sources.content`.
3. Set dimensions to 4096. The API returns 422 `invalid_shape`. The monitor does not show a successful 4096 run.
4. Run sparse GEMM at a legal shape. `verification_cases` contain computed errors. At least one unit test forces `abs_error > atol` and expects `fail`.
5. Benchmark response `median_seconds` equals the median of `sample_seconds` for that run. No response contains `842`, `296`, or `2.84` unless that median was measured.
6. History page 2 requests `offset=20` and does not throw. Header totals equal `COUNT(*)`.
7. Dashboard `window=7d` and `window=30d` return different `throughput` arrays when the underlying dates differ, and equal arrays when no runs exist in either window.
8. Change the display name, reload, and read it back from `GET /api/settings`.
9. With `AGNES_API_KEY` unset, analyze stores `failed` and the analysis screen shows the error. With the key set, a succeeded analysis stores `model = agnes-3.0-flash` and a suggestion source, and that source is absent from the `kernel_id` of every run.
10. `npm run typecheck` and `pytest` both exit 0. `typecheck` fails if `showToast` is referenced outside its scope again.
