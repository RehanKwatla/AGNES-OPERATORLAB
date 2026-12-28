# Release readiness

## Candidate

Release branch `release/g01-production-sync`; G-01 review tip was `73aac9eadb9729dace01ab19935ce3d291f9537d`. The G-04 implementation adds a bounded provider probe, fail-closed checks, a worker entrypoint, telemetry corrections and tests.

## Ready

- Scoped release diff preserves main routing and project workflows.
- Live API surface comparison passed.
- Migration round trip passed with no new migration.
- Frontend build passed.
- Backend suite passed, 230 tests.
- Local denied namespace behavior now fails closed.

## Blockers

- Render target namespace creation has not been tested.
- Render currently defines the combined API/worker service and `required` isolation. With unsupported namespaces, combined startup intentionally fails. A separate API role requires `RQ_ASYNC=true` and a verified worker service. This deployment configuration change is not made here.
- No exact Vercel deployment SHA evidence.
- Antigravity W-01 remains in the shared development workspace and is excluded from this release candidate. Reconcile and re-test its changes before production promotion.
- Trae's execution-provider architecture remains separate. Review the provider interface before selecting a future provider.

## Required next steps

Run the exact candidate on the intended execution host. Require a successful namespace probe and adversarial isolation tests there, or configure a separate API-only service plus a verified execution provider. Then compare the release to current origin/main, run CI, inspect the final diff, and only then request production promotion approval. Do not deploy while the execution boundary or service role remains unresolved.
