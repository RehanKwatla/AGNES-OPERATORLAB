# G-04 test results

| Check | Evidence |
| --- | --- |
| Focused probe/startup tests | 13 passed in 4.08 seconds before final test expansion |
| Backend suite, final committed implementation | 230 passed in 94.40 seconds, isolated PostgreSQL and Redis, Linux Docker with SYS_ADMIN, NET_ADMIN and unconfined seccomp |
| Required startup on default Docker | Refused with namespace permission denial |
| FastAPI combined lifespan, required, failed probe | Refused startup |
| Worker startup, required, failed probe | Refused startup |
| API-only role | Starts with RQ_ASYNC=true, reports local isolation unverified and rejects local execution |
| Worker startup with local namespace capabilities | Probe passed, return code 0 |
| Bubblewrap namespace restriction | Default Docker probe failed as expected; a separate run with explicit local capabilities passed |
| PostgreSQL migrations | Upgrade 0001, upgrade head, downgrade 0001, upgrade head succeeded; current revision 0002_candidate_batches |
| Frontend TypeScript and production build | Passed on the G-01 candidate before G-04 backend-only changes |

The privileged local Docker flags were only used for verification. They are not added to production configuration. Render runtime evidence is unavailable.
