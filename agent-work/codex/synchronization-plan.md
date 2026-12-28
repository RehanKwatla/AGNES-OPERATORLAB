# Production synchronization plan

## Proposed release

The local branch `release/g01-production-sync` is based on `c3eb82b`. The proposed code commit is `1027dd6d32c296afafe67c2e28f2ef07abe9bf97`. The integration applies the feature changes in backend, src and render.yaml using a three-way patch from the common ancestor. It preserves main's `vercel.json`, unrelated production changes and the extension. The single website conflict was resolved manually. Review the release diff against main and the verification record before approval.

The relevant feature commits are `367d74b`, `40307a9`, `53a7419`, `8a572e5`, `80b9421` and `4821878`. The release includes their scoped file changes and compatible feature work between them. Do not merge the entire feature branch.

## Release gates

1. Obtain explicit production approval for the exact release commit. Re-fetch main and rebase or reapply the scoped patch if main moved. Re-run tests after any change.
2. Confirm Render's linked branch, Docker root and environment key settings. Preserve database, Redis, JWT and Agnes configuration. Confirm the service can execute the exact Bubblewrap namespace flags and that a denied operation fails closed. Check `sandbox_bwrap_runtime_available` and `sandbox_backend` in health, then perform a real isolated execution. HTTP 200 alone is insufficient. Do not relax isolation to bypass a platform restriction.
3. Confirm Vercel's production branch and retain the /api rewrite to Render. Verify authenticated batch creation, polling, partial results, review and run workflows in staging with a test account. Coordinate W-01 separately because its interface is not included in the committed feature HEAD.
4. Check the current Alembic revision and backup policy. Both branches have the same migration chain. The entrypoint runs upgrade head before serving traffic.
5. Deploy only after approval. Verify the actual deployed SHA, health fields, authenticated workflow and an isolated test execution. If namespace support is unavailable, use a supported sandbox host or stop the release.

## Rollback

Restore the previously successful Render deployment and Vercel deployment for the recorded production SHA after checking current deployment IDs. Revert any Render environment or blueprint changes through the deployment controls. The proposed code introduces no new Alembic revision. Do not downgrade a live database without a separate backup and impact review. Re-check health and authenticated workflows after rollback.

## Approval boundary

No push to main, production configuration update or deployment was performed. A release branch exists locally only. Approval must explicitly authorize the production promotion and deployment after the runtime and staging gates are met.
