# G-01 release review

## Reviewed refs

- Production base: `c3eb82b8433ddf392bb66739baab76d3a9d72f58`
- Feature reviewed: `4821878a84d25c7c95e26a65973b0592154e4bbf`
- Scoped release review tip: `73aac9eadb9729dace01ab19935ce3d291f9537d`

The release worktree started at main and applied scoped website/backend/render changes with three-way context. This avoided dropping main-only changes.

## Findings

- `vercel.json` is byte-for-byte retained from main, including same-origin `/api/:path*` routing to Render.
- Production project controls remain in `src/App.tsx`, `src/hooks/useLab.ts`, and `src/live-panels.tsx`. The UI conflict was resolved by keeping main's active-project selection and save/run controls. Feature error feedback and the identical baseline/candidate warning remain.
- API path and schema field/required-field sets match the live OpenAPI observation for 35 paths. Live requests confirmed public health and proxy routing. Authenticated production execution was not attempted.
- No migration file differs from production main. PostgreSQL upgrade/downgrade/upgrade finished at `0002_candidate_batches`.
- No VS Code extension path is in the release diff.
- Feature's sandbox and Render blueprint changes are included. A runtime namespace probe now distinguishes executable presence from usable isolation.

## Release risks

The Render free container's namespace support is not established. Default local Docker denies the required namespaces. This release fails startup on a combined/worker service with `required` isolation and failed probe. The Render blueprint currently defaults to the combined API and execution role, so an incompatible Render host would lose API availability until the role is separated or supported isolation is provisioned. Do not approve production promotion until the deployment topology and namespace probe pass on the actual target. See release-readiness.md.
