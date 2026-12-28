# Blockers Log

| ID | Owner | Severity | Blocker | Status |
|---|---|---|---|---|
| BLK-001 | ALL | HIGH | Docker Desktop daemon not running on Windows host for container-level `bwrap` check | RESOLVED (daemon started; container tests executed in G-02) |
| BLK-002 | COMMAND | HIGH | Rotate API key previously shared in chat before production deployment | OPEN |
| BLK-003 | TRAE/CODEX | HIGH | Candidate execution is not isolable on the current Render free **web** configuration | OPEN — remediation plan drafted (`agent-work/trae/migration-plan.md`); closes after Stage 3 verification |
| BLK-004 | OPERATOR | HIGH | No execution-provider credential in repo (`RENDER_API_KEY`/`E2B_API_KEY`/`FLY_API_TOKEN` absent) — blocks provider POC/provisioning | **OPEN / UNRESOLVED (Cycle 4.5C)** — provider selected (E2B primary; Render Sandboxes fallback); provisioning BLOCKED on credential **+ explicit cost approval**; AT-1..AT-10 not run |
| BLK-005 | OPERATOR | MEDIUM | Render Sandboxes is **public beta** (API/limits may change); mitigated by the swappable `ExecutionProvider` interface + E2B fallback | OPEN |
| BLK-006 | ENGINE | MEDIUM | Harness self-reported timing (T-6): candidate runs in the harness process, so `perf_counter`/`metrics.json` are tamperable. **REPRODUCED in Cycle 4** (83 ms forged to 1 ns); fork-based countermeasure proven as a prototype only, not integrated | OPEN — fix is Phase 5 |
| BLK-007 | CODEX/TRAE | MEDIUM | Provider **probe config ≠ execution config** (`isolation.py` probes `--ro-bind / /`; `sandbox.py` executes a minimal allowlist) — a "verified" probe does not validate the argv that runs candidate code | OPEN (new, Cycle 4 — Deliverable E D-1) |
