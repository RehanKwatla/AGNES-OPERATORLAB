# Backend regression report

Current release HEAD under test: `e37dbe3f14b3d4a507cee60a1903434cac1525ae`.

A fresh backend image was built from the exact release worktree. The full test command runs in an isolated PostgreSQL 16 / Redis 7 test environment and a Linux container with the namespace capabilities required by the existing Bubblewrap adversarial suite. Those privileges are local test-only settings.

G-04 tests in `backend/tests/test_g04_sandbox_startup.py` cover missing executable, successful probe, nonzero namespace return, permission-denied classification, timeout, missing file and permission exceptions, sanitized environment, cache behavior and invalidation, required startup failure, auto-mode execution refusal, disabled-mode policy, API-only queue requirements, worker and ASGI startup refusal, and truthful rejected-run telemetry.

The earlier Cycle 2 report of 230 passing tests is historical and was not used as current evidence. Current fresh suite output and counts will be appended after the test process completes. A passing privileged-container suite does not establish support on the Render host. Default Docker namespace denial is separately verified.
