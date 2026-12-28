# G-01 investigation

## Scope and outcome

Website and supporting backend only. No production deployment or deployment-branch update was performed. A local release branch, `release/g01-production-sync`, starts at production main and integrates the scoped changes in code commit `1027dd6d32c296afafe67c2e28f2ef07abe9bf97`. The VS Code extension is untouched.

## Git evidence

| Reference | Commit |
| --- | --- |
| Local feature and fetched feature | `4821878a84d25c7c95e26a65973b0592154e4bbf` |
| Fetched origin/main | `c3eb82b8433ddf392bb66739baab76d3a9d72f58` |
| Merge base | `f82c2708c105434fbb646251652c8e7a6060eb44` |

The branches diverge. Main contains production routing, authentication and workspace fixes that have equivalent or different implementations on the feature branch. Keep the main Vercel rewrite and preserve its project controls. The feature includes `367d74b` (FIR and operator coverage), `40307a9` (Alembic and tests), `53a7419` (generation defaults and timeout), `8a572e5` (Bubblewrap), `80b9421` (Render policy and health), and `4821878` (failure diagnostics). The scoped integration includes the intervening backend and website changes. It excludes extension files and retains main-only deployment routing.

Main-only history includes `05f88cb`, `170be69`, `fbbfb66`, `78a9e45`, `29d6a6a`, and `c3eb82b`. Feature has related changes under different hashes. A three-way scoped patch produced a conflict in `src/live-panels.tsx`. The resolution kept main's project selection and run controls and added the feature error feedback and identical-code warning.

## Deployment evidence

GitHub deployment history reported a successful `main - agnes-operatorlab-api` deployment for `c3eb82b8433ddf392bb66739baab76d3a9d72f58` on 2026-12-28 at 11:49 UTC. This identifies the recorded Render deployment, not a cryptographic attestation of the running container. Both the direct Render health endpoint and Vercel's same-origin health proxy returned HTTP 200 with status ok, Agnes configured and synchronous execution. The response lacked the proposed sandbox fields.

The live OpenAPI document reported API version 1.0.0 and 35 paths. Its path set and schema property/required-field sets matched the proposed release. This does not establish equivalent runtime behavior or field constraints. The exact Vercel deployment SHA and dashboard branch setting remain unverified.

## Configuration and risks

`render.yaml` specifies Docker, root directory backend, Dockerfile and context relative to that root, and the API health path. No explicit branch is set in the blueprint. GitHub's deployment record shows main. Render dashboard settings and actual environment values were not accessible. Main's `vercel.json` proxies /api to the Render service and is retained. The feature deletes that file, so copying the feature tree would break the known routing configuration.

The new Render blueprint requests required OS isolation. The image installs Bubblewrap, but the default local Docker probe failed with namespace permission errors. A privileged capability test is not evidence that Render permits these operations. The feature checks for the executable when reporting capability, and its startup check is not wired into the FastAPI lifespan. The proposed release adds a cached namespace probe, reports its result in health and blocks execution when the probe fails. The API remains available for authentication and workspace operations. Restart the service after changing host permissions to refresh the cached result. Runtime namespace support and a real isolated execution on the target host remain release gates.

No migration files differ between main and feature. PostgreSQL migration verification is recorded in verification-results.md. No secret values were collected or included.
