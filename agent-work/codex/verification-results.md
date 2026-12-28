# Verification results

## Completed checks

| Check | Result |
| --- | --- |
| Git fetch and graph | Main and feature diverge at `f82c270`. |
| Render deployment record | Successful deployment recorded for `c3eb82b` from main. |
| Direct and proxied health | HTTP 200, status ok, Agnes configured, rq_async false. |
| Live OpenAPI | Version 1.0.0, 35 paths. Proposed release has the same paths and schema property/required-field sets. |
| Batch authorization | Unauthenticated batch detail request returned HTTP 401. |
| Frontend typecheck and Vite build | Passed in the isolated release worktree. |
| Backend Docker image build | Passed, Python 3.12 slim with Bubblewrap installed. |
| PostgreSQL migration | Passed upgrade to 0001, upgrade to 0002, downgrade to 0001, upgrade to 0002. Final revision 0002_candidate_batches. |
| Default Docker namespace probe | Failed with operation not permitted. Bubblewrap version 0.12.0 was installed. |
| Local namespace probe with added SYS_ADMIN and NET_ADMIN and unconfined seccomp | Passed. This is a local test environment only. |
| Final backend suite | 217 passed in 88.48 seconds with the above local container capabilities and isolated PostgreSQL/Redis. |
| New runtime probe on default Docker | Binary present, runtime unavailable, backend reports os-isolation-unavailable. Required-policy check raised as expected. |

## Outstanding

Target-host isolation evidence is required before promotion. The proposed runtime probe verifies namespace creation, and the privileged test run exercises the full worker path. Neither establishes Render host support. No production deployment was triggered. Vercel deployment SHA, Render dashboard settings, live environment overrides and Render namespace permissions remain unverified.

Proposed code commit `1027dd6d32c296afafe67c2e28f2ef07abe9bf97`. No changes were pushed to a deployment branch.
