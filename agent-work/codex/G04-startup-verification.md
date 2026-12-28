# G-04 startup verification

## Implementation

- `backend/app/engine/isolation.py` provides the bounded, typed probe and cached verification result.
- The probe runs the Bubblewrap namespace/mount command with a three second timeout, an allowlisted environment, captured return code and explicit permission, missing binary, timeout and launch error outcomes. Cache entries expire after 30 seconds and invalidate when executable identity changes.
- `backend/app/engine/sandbox.py` verifies at startup and checks again before each worker launch. Auto mode reports failed isolation while keeping non-execution API paths available. A failed run raises `sandbox_unavailable`. Disabled mode can never execute candidate code and is forbidden in a nonlocal environment or on Render.
- FastAPI lifespan calls startup verification. The worker starts through `python -m app.workers.start` and verifies its local boundary before consuming jobs.
- API-only role requires `RQ_ASYNC=true`, reports worker capability as unverified and rejects local execution. The API cannot infer remote worker capability from its own filesystem.
- A successful probe is not a lease. If namespace creation fails at actual execution after a cached success, the provider launch is rejected and execution telemetry is marked unconfirmed.

## Observed evidence

With required isolation in the default Docker container, Bubblewrap existed but the namespace probe returned permission denied. Capability status was unavailable, API combined startup refused, worker startup refused, and candidate execution produced a typed unavailable result. With explicit local Docker namespace privileges, a probe returned zero and the worker startup check passed. The full isolated worker suite also passed in that privileged local setup. This says nothing about Render's host permissions.

## Policy matrix

| Mode | Failed probe | Startup | Candidate execution |
| --- | --- | --- | --- |
| required, combined or worker | unavailable | refuses startup | blocked |
| auto, combined | unavailable | API remains available | typed 503 / rejected report |
| required, API-only | local worker status unverified | starts only with RQ_ASYNC | direct execution blocked, queued work must be handled by verified worker |
| disabled, local | explicitly unavailable | may serve local non-execution routes | blocked |
| disabled, production or Render | forbidden | configuration access fails | blocked |
