# API

Base path: `/api/v1`. Authenticated routes expect `Authorization: Bearer <token>`.

Errors use `{ "error": { "code", "message", "details" } }`. A resource owned by another account is `404`, not `403`.

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/health` | no | Database `SELECT 1` and Redis ping. `503` if either fails. |
| POST | `/auth/register` | no | Create a user, workspace, and settings. |
| POST | `/auth/login` | no | Return a JWT. Rate limited per client address. |
| GET | `/auth/me` | yes | Current user and workspace. |
| GET | `/operators` | no | Operator catalogue. Only `sparse-gemm` is executable. |
| GET | `/operators/{id}` | no | One operator. |
| GET, POST | `/projects` | yes | List and create projects. |
| GET, PATCH, DELETE | `/projects/{id}` | yes | Read, update, or delete one project. |
| GET, POST | `/experiments` | yes | List and create experiments. |
| GET, DELETE | `/experiments/{id}` | yes | Read or delete one experiment. |
| POST | `/experiments/{id}/candidate` | yes | Store an editor candidate. This does not verify it. |
| POST | `/experiments/{id}/analysis` | yes | Ask Agnes for a static review. Fails closed when the key is missing. |
| POST | `/experiments/{id}/suggestions` | yes | Store an Agnes candidate and keep the baseline. |
| POST | `/sources/{id}/review` | yes | Approve or reject a suggestion. Approval is not a numerical pass. |
| POST | `/runs` | yes | Execute the experiment in the sandbox. |
| POST | `/runs/{id}/rerun` | yes | Queue another run with the same experiment seed and sources. |
| GET | `/runs/{id}` | yes | Run record. |
| GET | `/runs/{id}/status` | yes | `queued`, `running`, `succeeded`, or `failed`. |
| GET | `/runs/{id}/results` | yes | Verification and benchmark. Speedup is null unless verification passed. |
| GET | `/benchmarks/compare?left=&right=` | yes | Side-by-side runs. A failed verification is not a successful optimization. |
| GET | `/history` | yes | Experiments with the latest run. |
| GET | `/history.csv` | yes | CSV export. Cells that start with `=`, `+`, `-`, or `@` are prefixed. |
| GET | `/activity` | yes | Activity for the signed-in user. |
| GET, PATCH | `/settings` | yes | Profile and workspace defaults. |

Sparse GEMM inputs are rows, columns, and inner dimension from 1 to 512, density in `(0, 1]`, dtype `float64`, and a positive absolute tolerance. The comparison rule is `abs(candidate - reference) <= atol + rtol * abs(reference)` with `rtol` of 0 for API runs.
