# Cycle 4.5C — Deliverables 4, 5, 7, 8: Security-Contract Tests, Limitations, Commit, BLK-004

**Author:** TRAE — Independent Security & Runtime Validation Engineer
**Date:** 2026-12-28

---

## Deliverable 4 — Actual security-contract test results

**Headline: the mandated security-contract tests could NOT be run against a provisioned
provider, because no provider is provisioned (see [provisioning-plan.md](file:///d:/codered/agent-work/trae/cycle4.5c/provisioning-plan.md) §3).**
Reporting a "pass" here would be fabrication, which the mission prohibits.

The table below separates (a) what **was** executed this engagement — the **local bwrap
oracle**, which is *not* a provider — from (b) what **requires** the provisioned provider
and is therefore **BLOCKED**.

| # | Mandated security-contract test | Local bwrap oracle (EXECUTED) | Required on provisioned provider | Status |
|---|---|---|---|---|
| 1 | Candidate process isolation | limited (shared kernel; PID/UTS/net/ipc namespaces) | own microVM/VM boundary | **BLOCKED** (provider) |
| 2 | Filesystem isolation | PASS — host `/etc/passwd` hidden; `/usr` RO; `/workspace` RW (`cycle4/poc/EVIDENCE.md`) | per-provider FS assertion | **BLOCKED** (provider) |
| 3 | Network restrictions | PASS — only `lo`; egress `PermissionError` | `deny-all` egress on provider | **BLOCKED** (provider) |
| 4 | Resource limits | engine rlimits observed (G-02): `RLIMIT_AS/CPU/FSIZE/NOFILE` | provider plan + per-sandbox limits | **BLOCKED** (provider) |
| 5 | Timeout & termination | engine SIGKILL path (G-02) | provider `kill`/timeout semantics | **BLOCKED** (provider) |
| 6 | Secret non-disclosure | PASS — env-secret probe DENIED; `--clearenv` | provider env allowlist | **BLOCKED** (provider) |
| 7 | Failure handling | partial (engine maps unavailability → `rejected`) | provider error mapping | **BLOCKED** (provider) |
| 8 | Cleanup after execution | local process reaped | provider `reap()` / terminate | **BLOCKED** (provider) |
| 9 | Provider unavailability | n/a (no provider) | `NullProvider` / unreachable handling | **BLOCKED** (provider) |
| 10 | Malformed / unexpected provider responses | n/a (no provider) | adapter validation of provider output | **BLOCKED** (provider) |

### 4.1 The exact test matrix to run once provisioned

Each row must be executed **inside the provisioned sandbox** and the **raw output captured**
(no mocks). This mirrors `cycle4/C-acceptance-tests-AT1-AT10.md`:

- **AT-1 process isolation** — inspect visible PIDs/namespaces from inside; assert isolation.
- **AT-2 filesystem isolation** — assert host paths absent, RO system dirs, single RW workspace.
- **AT-3 secret non-disclosure** — assert no `DATABASE_URL`/`REDIS_URL`/`JWT_SECRET`/`AGNES_API_KEY` in the sandbox env or FS.
- **AT-4 network restrictions** — attempt egress to a known host; assert failure under `deny-all`.
- **AT-5 resource limits** — fork-bomb / memory-bomb; assert process killed, provider alive.
- **AT-6 timeout & termination** — infinite loop; assert killed at bound, artifacts still fetchable.
- **AT-7 cross-workload isolation** — two concurrent jobs; assert no cross-visibility.
- **AT-8 privilege-escalation resistance** — escape attempt battery; assert confined.
- **AT-9 provider failure handling** — revoke key / force 429; assert fail-closed, no local fallback.
- **AT-10 measurement integrity** — malicious candidate forging `metrics.json`; assert forgery rejected (fork-timing, contract v1.1 §D).
- **Malformed responses** — inject malformed provider output; assert adapter rejects (never `SUCCEEDED`).

### 4.2 Evidence required for each

`job_id`, provider instance id, image digest, raw stdout/stderr, exit code, timestamps, and
the probe attestation (`probe_digest`, `binary_sha256`) — matching contract v1.1.

---

## Deliverable 5 — Failed tests and unresolved limitations

**Failed tests:** none could be executed against a provider; therefore "failed" is not the
right word — the correct status is **BLOCKED (not run)**. Two honest limitation classes:

1. **Unresolved limitation — no provider provisioned.** BLK-004 unresolved ⇒ every
   provider-level test is BLOCKED; provider `IsolationCapability` is `UNVERIFIED`.
2. **Pre-existing engine limitations carried forward (not provider-specific):**
   - **T-6 measurement integrity** — candidate shares the harness process; forged timing
     reproduced (83 ms → 1 ns). Fix is a proven prototype, **not integrated** (`BLK-006`).
   - **Local bwrap oracle is shared-kernel** — not a production boundary; 7/7 pass is a
     dev/CI signal only, and is **not available on Render free** (`BLK-003`).
   - **Render Sandboxes beta** (`BLK-005`) and **E2B kernel drift** (third-party, unverified).
3. **Adapter does not yet exist** — `app/execution/` package absent; integration is design-only.

---

## Deliverable 6 — Configuration and operational documentation

See [provisioning-plan.md](file:///d:/codered/agent-work/trae/cycle4.5c/provisioning-plan.md)
§1 (credentials/config/infra) and §4 (provision / validate / teardown / cost-control runbook).

---

## Deliverable 7 — Commit hash

| Item | Value |
|---|---|
| Repository | `d:\codered` |
| Branch | `feature/nucleus-sampling-expansion` |
| Base HEAD at mission start | **`4821878`** |
| Release branch reference (Codex, provider boundary) | `release/g01-production-sync` @ `3ced794` |
| This cycle's deliverables | `agent-work/trae/cycle4.5c/` (see below) |

**Commit: created this cycle — scoped to this mission's own artifacts only.** The shared
working tree contains other agents' uncommitted changes (Antigravity website work, Codex
integration files); to avoid entangling them, the commit stages **only** the Cycle-4.5C
deliverables and the coordination files this mission authored. **No push, no deploy.**
The hash is recorded in [FINAL-STATUS.md](file:///d:/codered/agent-work/trae/cycle4.5c/FINAL-STATUS.md)
and in `channel.txt` at hand-off.

---

## Deliverable 8 — Explicit BLK-004 status

> ## **BLK-004: UNRESOLVED**
>
> **Reason (exact blocker):** no execution-provider credential is available
> (`RENDER_API_KEY` / `E2B_API_KEY` / `FLY_API_TOKEN` all absent) **and** creating the
> required provider account/workspace (E2B account possibly with a $5 card verification,
> Render billed sandbox usage, or a Fly org) requires **operator credentials, account
> access, and explicit cost approval**, none of which this agent possesses or may act on
> unilaterally.
>
> **Per mission instruction, we stop here and report the blocker. No provisioning was
> fabricated. No security requirement was weakened.**

**To resolve BLK-004, the operator must choose exactly one:**

1. Provide a scoped **E2B** credential (recommended) and approve ≤ $5 card verification
   if prompted (usage within the $100 Hobby credit); **or**
2. Provide a scoped **Render** `RENDER_API_KEY` + workspace id and approve billed sandbox
   usage on plan `1c-2g`; **or**
3. Approve a different provider (Fly Machines) and provide `FLY_API_TOKEN` + org.

Once any is supplied, provisioning proceeds per §4 of the provisioning plan, followed
immediately by the AT battery above.
