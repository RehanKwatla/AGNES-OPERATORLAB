# ExecutionProvider integration review

## Reviewed proposal

Reviewed Trae's `agent-work/trae/execution-provider-contract.md`. It is a design document; this release does not contain `app/execution/contract.py`, a provider registry, an orchestrator, or Render/E2B adapters.

## Compatible design points

- The engine should call a provider boundary and leave numerical comparison in the trusted control plane.
- Baseline and candidate should get separate execution jobs.
- Requests should carry only a minimal environment.
- The provider must verify startup and fail closed.
- Result artifacts must be validated by trusted code.
- A null/unconfigured provider must reject execution.

G-04 adds `app/engine/isolation.py` for local runtime probing and typed unavailable errors. `sandbox.py` remains the local Bubblewrap execution adapter, and `run_worker` retains the current WorkerResult shape. This is a modest seam, not Trae's full contract integration.

## Required contract changes before implementation

1. Validate positive, bounded timeout, memory, sample, warmup, source and input sizes in `ExecutionRequest`.
2. Normalize `ArtifactSpec.path` beneath the workspace and reject traversal/absolute paths. Enforce `max_bytes` while receiving artifacts, before buffering full outputs.
3. Use an explicit environment allowlist in addition to forbidden secret names. Validate key syntax and bound values.
4. Treat provider/id/isolation values as untrusted metadata. Derive provider identity from configured adapter and require control-plane evidence before reporting isolation.
5. Define timeouts for submit/status/fetch/reap, idempotency and retry rules, cancellation races, terminal-state transitions and cleanup failure behavior.
6. Clarify whether `verify_startup` tests basic namespace availability or the full AT-1…AT-10 provider acceptance suite. The current local namespace probe establishes only that the requested namespace/mount command starts.
7. Define bounded artifact/result transfer and integrity checks, such as content hash and maximum serialized result size.

## Integration decision

Do not add the proposed cloud provider or mark it operational. No contract source module or updated contract was supplied. Implementing a speculative adapter would leave lifecycle, size and proof semantics underspecified. A follow-on implementation can wrap `run_worker` behind the hardened contract and prove result parity in the provisioned local executor. Production provider work remains blocked on provider provisioning and acceptance evidence.
