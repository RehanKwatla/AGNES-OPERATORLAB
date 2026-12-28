# Cycle 4.5C — Deliverables 3 & 6: Provisioning Plan, Configuration, Operations, and Teardown

**Author:** TRAE — Independent Security & Runtime Validation Engineer
**Date:** 2026-12-28
**Status: PROVISIONING NOT PERFORMED — BLOCKED (see §3).** No paid resource was created;
no credential was requested from a live system; nothing was fabricated.

---

## 1. Required credentials, account configuration, and infrastructure

### 1.1 E2B (recommended primary)

| Item | Value |
|---|---|
| Credential | `E2B_API_KEY` (from console.e2b.dev → API keys) |
| Account | E2B account. Hobby tier is free with a **$100 usage credit**; some accounts must verify with a **one-time $5 card payment** (non-refundable, credited as usage) |
| Infrastructure | A custom **Template** (image) = base `python:3.12-slim` + `numpy`/`scipy` + `harness.py`; a sandbox per execution |
| Control-plane config (new) | `EXECUTION_PROVIDER=e2b`, `E2B_API_KEY=<secret>`, `E2B_TEMPLATE=<name>`, `E2B_SANDBOX_TIMEOUT=<s>` |
| Network | Restrict internet access on the sandbox (deny egress) — **must be confirmed against E2B docs before AT-4** |
| Secret boundary | No AGNES secret is passed into the sandbox env; only allowlisted keys cross |
| Teardown | `kill` the sandbox after every run; delete the Template at decommission |

### 1.2 Render Sandboxes (fallback)

| Item | Value |
|---|---|
| Credential | `RENDER_API_KEY` (`rnd_…`, from Account Settings) + **workspace ID** (`tea-…`) |
| Account | Existing Render workspace (Hobby exists); **sandbox usage is billed** |
| Infrastructure | A **sandbox group** (`sbg-…`); a **custom image import** (linux/amd64, must include `/bin/sh cat mkdir mount pivot_root umount` — the released `python` image satisfies this, VERIFIED in Cycle 2); sandboxes created per execution |
| Control-plane config (new) | `EXECUTION_PROVIDER=render_sandboxes`, `RENDER_API_KEY=<secret>`, `RENDER_SANDBOX_GROUP=sbg-…`, `RENDER_SANDBOX_IMAGE=<name>` |
| Network | `--network-policy=deny-all` (documented) |
| Secret boundary | Brokered credentials preferred (secrets referenced, not placed in sandbox env); otherwise allowlisted env only |
| Teardown | `render sandboxes stop <id> --confirm`; delete imported image; delete group |

### 1.3 Fly Machines (not recommended as primary)

Credential `FLY_API_TOKEN` + org; a Fly App + Machine image; **you** build the
create/exec/stop/destroy orchestration (no managed code-exec API). Highest operational cost.

---

## 2. Integration approach (through contract v1.1)

1. Create the `backend/app/execution/` package: `contract.py` (already specified in
   `cycle4/A-…`), `registry.py` (`EXECUTION_PROVIDER` selects the adapter; default `null`
   ⇒ fail closed), and the chosen adapter.
2. The adapter implements `capabilities / healthcheck / verify_startup / submit / status /
   fetch / cancel / reap` and returns the **four orthogonal statuses**. `verify_startup()`
   must run an **executable** probe in the provisioned provider and raise
   `IsolationUnavailableError` otherwise (never string-inspection).
3. Single engine integration point: `runner.py _run_case` calls the orchestrator instead of
   `run_worker`; `compare()`/`speedup` stay in the control plane.
4. Preserve the G-04 fail-closed behaviour and do **not** touch Codex's `isolation.py`
   semantics except to route through the provider interface.

*(No code is written this cycle — blocked pending a provisioned provider.)*

---

## 3. BLOCKER — why provisioning did not occur

**Provisioning is blocked by credentials and cost approval. Per the mission, we stop and
report the exact blocker; we do not fabricate a successful provisioning.**

| # | Exact blocker | Evidence |
|---|---|---|
| B-a | **No provider credential exists** — `RENDER_API_KEY`, `E2B_API_KEY`, `FLY_API_TOKEN` are all absent from the repo and environment | repo search; [config.py](file:///d:/codered/backend/app/config.py) has no provider settings; [blockers.md](file:///d:/codered/agent-communication/blockers.md) BLK-004 |
| B-b | **Cost/account approval required** — creating an E2B account (and possibly a $5 card verification), a Render sandbox group with billed usage, or a Fly org are actions I cannot take and must not take without the operator's explicit approval | mission §"Obtain explicit approval before incurring costs or creating paid resources" |
| B-c | **No payment instrument / account access** available to this agent | environment |

**BLK-004 status: UNRESOLVED.**

The moment an operator supplies a scoped credential and approves cost, provisioning can
proceed exactly as in §1, followed by the AT battery in
[security-contract-tests.md](file:///d:/codered/agent-work/trae/cycle4.5c/security-contract-tests.md).

---

## 4. Operational runbook (to execute once unblocked)

### 4.1 Provision
1. Operator creates the provider account/workspace and issues a **scoped** API key.
2. Store the key as a control-plane-only secret (never in the repo, never in a sandbox).
3. Build/import the execution image (python + numpy/scipy + harness).
4. Record: provider, region, image digest, plan, account/workspace id (no secret values).

### 4.2 Validate
Run AT-1…AT-9 (Deliverable 4) inside the provisioned provider; capture raw output.
Only if all pass may `IsolationCapability` become `VERIFIED` and the UI claim flip.

### 4.3 Teardown
1. Kill/terminate all sandboxes/Machines created for validation.
2. Delete the imported image/Template and the sandbox group (Render) as applicable.
3. Revoke the scoped API key.
4. Record teardown evidence (list command output showing zero remaining resources).

### 4.4 Cost control
- E2B: keep within the $100 Hobby credit; set short sandbox timeouts.
- Render: use `1c-2g`, short runtime timeout, terminate promptly (billing is per running second).
- Fly: auto-stop Machines; smallest preset.

---

## 5. What is explicitly NOT done

- No credential created or requested from a live system.
- No paid/resource-creating API called.
- No local Docker substitution for a real provider (mission prohibition) — the local bwrap
  oracle remains clearly labelled dev/CI only.
