# Cycle 4.5C — Deliverables 1 & 2: Provider Comparison and Selection

**Author:** TRAE — Independent Security & Runtime Validation Engineer
**Date:** 2026-12-28
**Sources:** current official documentation fetched this cycle (Render Sandboxes docs, E2B docs/pricing, Fly Machines docs/pricing). URLs listed in §5.

> **Rule for this document:** a *documented* guarantee is a **vendor claim**, not a verified
> security property. Nothing here establishes isolation. The only thing that can move a
> provider to `IsolationCapability = VERIFIED` is running the AT battery (Deliverable 4)
> on a **provisioned** provider. **No provider is provisioned in this cycle.**

---

## 1. Preflight — current state (evidence)

| Check | Result | Evidence |
|---|---|---|
| `backend/app/execution/` package (adapter host) | **ABSENT** | `Glob backend/app/execution/**` → no files |
| Provider/env config in `config.py` | **ABSENT** (`sandbox_os_isolation` only; no `EXECUTION_PROVIDER`, no provider keys) | [config.py](file:///d:/codered/backend/app/config.py) |
| `RENDER_API_KEY` / `E2B_API_KEY` / `FLY_API_TOKEN` in repo | **ABSENT** | repo search; `blockers.md` BLK-004 |
| Provider boundary code (`isolation.py`, `require_sandbox()`) | **on codex `release/g01-production-sync` @ `3ced794`, not in this working tree** | `git branch -a`; [blockers.md](file:///d:/codered/agent-communication/blockers.md) |
| Working tree HEAD | `4821878` (`feature/nucleus-sampling-expansion`) | `git log` |
| Local bwrap isolation (privileged) | 7/7 probes PASS, 22/22 tests PASS — **dev/CI oracle only** | `cycle4/poc/EVIDENCE.md` |
| Local bwrap isolation (default container) | 7/7 probes BLOCKED | `cycle4/poc/EVIDENCE.md` |

The `ExecutionProvider` contract v1.1 (`cycle4/A-…`) is the integration seam. The provider
adapter must live in a new `app/execution/` package; it does **not** exist yet.

---

## 2. Deliverable 1 — Provider comparison

Legend: **DOC** = documented by the vendor (claim, not verified) · **DOC?** = documented but
not confirmed on the pages fetched this cycle · **ASSUMED** = not documented, inferred ·
**N/A** = not applicable. Third-party sources are marked **[3P]**.

| Attribute | Render Sandboxes | E2B | Fly Machines |
|---|---|---|---|
| **Isolation guarantee** | DOC "isolated OS environment", "isolated execution", contained filesystem. Hypervisor mechanism **not stated on the fetched page** (DOC?) | DOC "isolated Linux VM"; vendor states each sandbox runs in its own **Firecracker microVM** (own kernel) | DOC "fast-launching **VMs**"; hardware-virtualization boundary (KVM). Fly built the Machine as the unit of compute [3P: Firecracker-based] |
| **Network controls** | DOC: default allow-all egress; **`--network-policy=deny-all`**; HTTPS hostname allowlist (≤100 rules); non-HTTPS blocked when allowlisting | DOC: internet access is a sandbox setting; exact deny-all egress semantics **not confirmed this cycle** (DOC?) | DOC: Machines are VMs with a network stack; **you** must enforce egress (static egress IPs available). No managed "deny-all" toggle |
| **Filesystem isolation** | DOC: per-sandbox isolated FS, 40 GB writable; terminated ⇒ FS permanently deleted; blank image per sandbox | DOC: per-VM FS; persistence optional (pause preserves FS+memory) | DOC: **ephemeral storage, blank slate on every startup**; volumes optional |
| **Privilege boundary** | DOC: commands run **as root inside the sandbox**; image `USER` ignored | DOC: root inside the VM; **not** host root (KVM boundary) | DOC: VM boundary; root inside VM |
| **Resource limits** | DOC: compute plans 1c-2g … 32c-128g; memory billed on provisioned size | DOC: 1–8 vCPU / ≤8 GiB (Hobby), ≤32 vCPU/32 GiB (Pro/Ent) | DOC: named CPU/RAM presets (shared-cpu-1x…performance-2x + RAM) |
| **Timeout enforcement** | DOC: runtime timeout 60 s–30 d (default 86 400 s) + idle timeout 300 s–86 400 s; `spawn().kill()` signals the process group | DOC: sandbox timeout + `set_timeout` at runtime; `kill()` | DOC: VMs auto-stop when the program exits; you control lifecycle |
| **Ephemeral execution** | DOC: ephemeral by default; terminate deletes FS; snapshots optional | DOC: ephemeral; pause/kill; kill ends it | DOC: ephemeral rootfs; blank on start |
| **Secret handling** | DOC: env vars set at creation (≤100, ≤256 KB); **brokered credentials** (≤25/group, 5 KB secret) — secrets referenced without being placed in the sandbox env | DOC: env vars passed to the sandbox; **no** managed secret-broker documented | No managed secret feature; **your** orchestrator decides |
| **Auditability** | DOC: sandbox lifecycle + outbound-connection **metadata collected**; CLI/SDK list/history | DOC: `get_info` (id, template, metadata, started/end); lifecycle-events API | DOC: Machine API (states, events) |
| **API reliability** | DOC: **public beta** ("APIs, defaults, limits might change"); rate limits published | DOC: GA; Hobby/Pro/Enterprise; 3B+ sandboxes started [3P] | DOC: GA |
| **Deployment complexity** | **Low** — CLI/SDK; import a Docker image (needs `/bin/sh cat mkdir mount pivot_root umount`); native to the existing Render deployment | **Low** — SDK + Template; simplest "run code" API of the three | **High** — no managed "execute code" API; you build create/exec/stop/destroy orchestration |
| **Cost / ops** | Usage-billed: $0.12/CPU-hour + $0.019/GB-hour; concurrency Hobby 100 / Pro 5 000; **Oregon only** | Hobby **FREE + $100 credit**, 10 concurrent, ≤1 h sessions; Pro **$150/mo** (+usage); $0.000014/s per vCPU | Free plan $5 usage/mo (≤3 Machines); smallest Machine **$2.19/mo**; many regions |

### 2.1 Hard caveats recorded honestly

- **Render Sandboxes is public beta** — a security-critical execution boundary on a
  beta API is a maturity risk (`BLK-005`). Deny-all egress *is* documented.
- **E2B kernel drift** — an E2B sandbox's underlying kernel image is rolled by E2B on
  their own schedule (third-party report **[3P]**, not an E2B guarantee). Marked
  **unverified**; a validation run cannot re-derive a fixed kernel identity.
- **Fly Machines** give no managed code-execution API ⇒ the trust boundary depends on
  our own orchestration, which we have **not** built.
- None of the three documents an *auditable, per-execution isolation attestation*
  (probe digest / binary hash) matching contract v1.1 §attestation — this must be
  synthesized by the adapter.

---

## 3. Deliverable 2 — Selected provider and security rationale

### 3.1 Recommendation

**Primary: E2B.**   **Fallback: Render Sandboxes.**

### 3.2 Rationale (E2B primary)

1. **GA, not beta.** Render Sandboxes is explicitly public beta; Fly requires us to build
   the boundary. E2B is GA. For a path that will be claimed to *isolate untrusted code*,
   a beta execution API is the weakest maturity posture (BLK-005).
2. **Documented hardware isolation.** E2B states each sandbox runs in its **own Firecracker
   microVM**, i.e. a KVM hardware boundary rather than a shared kernel — the strongest
   documented boundary among the three, and strictly stronger than the local bwrap oracle.
3. **Vendor diversity + self-host escape hatch.** E2B is self-hostable (Apache-2.0). If the
   managed tier is rejected, the same adapter can target a self-hosted deployment, reducing
   single-vendor/supply-chain risk.
4. **Lowest-friction honest validation.** The Hobby tier's **$100 credit** allows a genuine
   AT battery run at ~zero marginal cost — the cheapest way to obtain the *execution
   evidence* the mission demands, without weakening any requirement.

### 3.3 Rationale (Render Sandboxes fallback)

Choose Render Sandboxes instead if the org requires a **single vendor** (control plane
already deploys on Render via [render.yaml](file:///d:/codered/render.yaml)). It offers the
best documented **`--network-policy=deny-all`** (AT-4) and **brokered credentials** (the
cleanest match to "keep credentials outside candidate-accessible environments"), at the cost
of beta-API risk and an Oregon-only region.

### 3.4 What this recommendation is NOT

- It is **not** an isolation claim. Both candidates are `IsolationCapability = UNVERIFIED`
  until AT-1…AT-9 pass on the provisioned provider.
- It does **not** weaken the contract: `SUCCEEDED` still requires
  `IsolationCapability == VERIFIED` (contract v1.1 invariant).
- Fly Machines is **not** selected as primary because it offloads the boundary design to us;
  it remains a viable self-hosted-VM path if all managed options are rejected.

---

## 4. Decision point for the operator

Provisioning any provider incurs **cost and/or account creation**, which the mission
requires us to get **explicit approval** for *before* acting. See
[provisioning-plan.md](file:///d:/codered/agent-work/trae/cycle4.5c/provisioning-plan.md) §3
for the exact credentials/approvals required and the current blocker.

---

## 5. Sources (fetched this cycle, 2026-12-28)

- Render Sandboxes: https://render.com/docs/sandboxes · /docs/sandboxes-creating · /docs/sandboxes-executing · /docs/sandboxes-limits
- E2B: https://e2b.dev/docs · https://e2b.dev/pricing · vendor resource page "Best Code Execution Sandboxes for AI Agents in 2026" (Firecracker claim)
- Fly Machines: https://fly.io/docs/machines/ · /machines/overview/ · /docs/about/pricing/
- Third-party [3P]: forum/substack articles on Firecracker vs gVisor and E2B kernel drift (not vendor guarantees)
