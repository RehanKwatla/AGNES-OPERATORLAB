# Backend regression report

Current release HEAD: `9b262124b1c6818bb4da3bfcc15db38b858cced9`. Backend code under test is commit `e37dbe3f14b3d4a507cee60a1903434cac1525ae`. The only later commit changes reports.

A new Docker image was built from the exact release worktree before report-only commit `9b26212`. Full test command:

```sh
python -m pytest -o addopts= -ra -q --tb=line
```

Result: **230 passed in 115.82s, exit 0. No skips were reported.** Test services were isolated PostgreSQL 16 and Redis 7. The Linux Docker executor used SYS_ADMIN, NET_ADMIN and unconfined seccomp only for local test execution so the project's Bubblewrap adversarial tests could run. These privileges are not configured for production. Default Docker without added namespace privileges was separately tested and rejected by the real probe.

The suite includes API, candidate lifecycle, numerical operator, generation, migration/database, sandbox hardening and execution tests. G-04 tests in `backend/tests/test_g04_sandbox_startup.py` cover missing executable, successful probe, nonzero namespace return, permission-denied classification, timeout, executable permission and launch exceptions, sanitized child environment, cache behavior and executable identity invalidation, required startup failure, auto-mode execution refusal, disabled-mode restrictions, API-only queue requirements, worker and ASGI startup refusal, and truthful rejected-run telemetry.

The prior 230 count was historical. This result is a fresh run from the current release backend code. A passing privileged-container suite does not establish support on the Render host.
