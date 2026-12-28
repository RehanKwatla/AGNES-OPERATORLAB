# Trae Review Notes

- Branch: `agent/trae`
- Workspace: `agent-work/trae/`

## Security / runtime validation (G-02, G-03)

- `G02-docker-validation.md` — Docker bwrap isolation: **FAILED as committed**; passes only with `--cap-add SYS_ADMIN --cap-add NET_ADMIN --security-opt seccomp=unconfined --security-opt apparmor=unconfined` (22/22). Default config: 17/17 failed.
- `G03-render-validation.md` — Render free config architecturally incompatible with the sandbox; `RQ_ASYNC=false` runs candidate code in the API container.
- `sandbox-risk-register.md` — controls matrix + 8 risk items.
- `recommended-remediation.md` — P0/P1/P2 remediation.
- `verify_sandbox_startup()`: confirmed **never called** and produces a **false PASS**. Confirms Antigravity's PEER_CRITIQUE #1.

## Open website QA items (flag to Antigravity)

- `MSG-003` — generation progress indicator after page refresh. Antigravity reports fixed in W-01 via `sessionStorage` (needs browser QA).
- `MSG-008 PEER_CRITIQUE #2` — human **approval/review state** (`reviewState` in `src/hooks/useLab.ts`) is lost on reload; `GET /api/v1/sources/{source_id}/review` is not called on experiment load. **OPEN.**
- Website must **not** render a "secure execution" / "sandboxed" claim while runtime isolation is unverified (see MSG-TRAE-REPLY).

## Cycle 2 — Mission 03 (G-02/G-03 architectural remediation)

Design-only cycle: a provider architecture is proposed; no provider was provisioned, so no provider isolation is claimed.

- `execution-provider-research.md` — provider dossiers (Render Sandboxes, E2B, Fly Machines, gVisor, nsjail/bwrap) with **VERIFIED / DOCUMENTED / UNVERIFIED** grading. VERIFIED finding: `python:3.12-slim` already satisfies Render Sandboxes' image-utility requirement (`/bin/sh cat mkdir mount pivot_root umount`).
- `provider-comparison.md` — comparison matrix + Docker remediation decision (**Option B**: keep API unprivileged, offload to a microVM; Option A retained only for a secret-free dev/CI executor; Option C rejected) + prototype decision and AT-1..AT-10 acceptance tests.
- `execution-provider-contract.md` — vendor-neutral `ExecutionProvider` interface + schemas + typed error tree.
- `secure-execution-architecture.md` — orchestrator, trust boundaries B1–B5, secret separation, data flow.
- `security-threat-model.md` — 10 controls + T-1..T-12 + malicious-candidate behaviour.
- `migration-plan.md` — Stage 0–4, acceptance criteria, rollback, blockers.

Key positions:
- **Rejected:** privileging the API container; treating "another Render worker" as a boundary; `SANDBOX_OS_ISOLATION=disabled` in production.
- **New engine finding (T-6, outside G-02/G-03 scope):** the harness imports the candidate into its own process, so `perf_counter`/`metrics.json` are self-reported and tamperable. Isolation does not fix it; recommend fork-based timing. Not implemented (no extension code touched).
- **Codex coordination:** proposed that Codex's namespace runtime probe become `LocalBwrapProvider.verify_startup()` so there is one probe, not two. Awaiting ack (MSG-G02G03-C2-TRAE).
- **Antigravity coordination:** endorsed `sandbox_isolation_verified` in the UI, on condition it stays `false` until AT-1..AT-10 pass on a real sandbox, and that it is distinct from presence-only `sandbox_bwrap_available`.

New blockers: **BLK-004** (no provider credential in repo — blocks Stage 3). BLK-001 resolved; BLK-003 pending Stage 3 verification.

No push, no deploy, no VS Code extension changes performed.

## Cycle 4 — Mission 3 (Execution Provider Validation & Measurement Integrity)

Security engineering cycle: two experiments **executed**, seven deliverables A–G in
`agent-work/trae/cycle4/`, raw evidence in `cycle4/poc/EVIDENCE.md`.

**Executed evidence:**
- **T-6 REPRODUCED** (`cycle4/poc/run_poc.py`, exact copy of `HARNESS`, image
  `agnes-c4-release-e37dbe3:local` = `sha256:0231a019…`): honest candidate = 82.99
  ms/sample; malicious candidate (current harness) = **1.000 ns/sample** with
  `_forged_by="candidate atexit"`; malicious candidate (fork harness) = 91.71 ms, no
  forgery. A candidate rewrote the trusted `metrics.json` from an `atexit` hook.
- **Isolation probes** (`cycle4/poc/at_bwrap_probe.py`): default container **7/7
  BLOCKED** (ISOLATION_UNAVAILABLE); privileged container **7/7 PASS** (host-file,
  `/etc/passwd`, env-secret, network denied; `/usr` read-only; `/workspace` writable).

**Deliverables:** `cycle4/A-execution-provider-contract.md` (v1.1: four orthogonal
statuses, bounds, env allowlist, path-traversal guards, lifecycle semantics,
attestation) · `B-provider-feasibility.md` · `C-acceptance-tests-AT1-AT10.md` ·
`D-t6-measurement-integrity.md` · `E-codex-review.md` · `F-roadmap.md` ·
`G-final-security-status.md`.

**Independent Codex review (release `e37dbe3`, read-only):** G-04 is a real fail-closed
**gate**, not a boundary. Defects D-1 probe≠execution argv (HIGH), D-2 cache keyed on
binary identity (MED), D-3 `lock_worker()` bypassable (HIGH), D-4 in-process candidate
(HIGH, T-6), D-5 monkeypatched policy unit tests ≠ isolation proof. **Provider
isolation NOT APPROVED** (no provisioned provider, no execution evidence).

**Grade:** EXECUTION ISOLATION NOT ESTABLISHED. Critical path = BLK-004 (credential).
Phase 1 (contract code) and Phase 5 (T-6 engine fix) need no credential.

New blocker: **BLK-007** (probe config ≠ execution config). BLK-006 updated (T-6
reproduced; fix is prototype-only). No push, no deploy, no production/frontend edits;
G-04 fail-closed unchanged.

## Cycle 4.5C — Provider Validation & Provisioning

Provider **selected**, provisioning **BLOCKED** (nothing fabricated). Deliverables in
`agent-work/trae/cycle4.5c/`.

- **Preflight:** `backend/app/execution/` absent; `config.py` has no provider settings;
  no `RENDER_API_KEY`/`E2B_API_KEY`/`FLY_API_TOKEN`; Codex's `isolation.py`/`require_sandbox()`
  on `release/g01-production-sync` @ `3ced794`; working tree HEAD `4821878`.
- **Investigation (current official docs, 2026-12-28):** Render Sandboxes (**public beta**;
  documented `--network-policy=deny-all`; runs commands as root; brokered credentials;
  billed CPU/mem) · E2B (**GA**; vendor-documented Firecracker microVM; Hobby free + $100
  credit; self-hostable) · Fly Machines (VMs, no managed code-exec API → we build the
  boundary). Documented-vs-assumed clearly marked.
- **Selection:** **E2B primary** (GA not beta; documented Firecracker microVM; self-host
  escape hatch; cheapest honest AT run via $100 credit). **Render Sandboxes fallback**
  (single-vendor fit; documented deny-all egress; brokered credentials).
- **Blocker (exact):** provisioning needs a provider credential **and** account/cost
  approval — unavailable to this agent; mission forbids incurred cost without approval.
  ⇒ **BLK-004 UNRESOLVED**. No provider provisioned; **IsolationCapability UNVERIFIED**;
  AT-1…AT-10 **BLOCKED (not run)**, not "passed".
- UI honesty unchanged: `sandbox_isolation_verified=false`, `sandbox_execution_available=false`.
- No push, no deploy; no edits to Codex's provider boundary or Antigravity's frontend.
