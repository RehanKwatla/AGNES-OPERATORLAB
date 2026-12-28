# Security Policy

## Reporting a Vulnerability

Please do **not** open a public GitHub issue for security vulnerabilities, credential leaks, or sandbox escapes. Instead, contact the repository maintainers privately via GitHub Security Advisories on the repository page.

## Security Model & Known Limitations

- **Server-side secrets:** `AGNES_API_KEY`, `DATABASE_URL`, `REDIS_URL`, and `JWT_SECRET` stay strictly inside the backend service and are never passed to candidate subprocesses, MCP responses, or the VS Code extension.
- **Human-in-the-loop authorization:** MCP agents cannot self-approve candidate execution. Approvals are bound server-side to the authenticated `user_id`, `experiment_id`, `candidate_sha256`, and `workload_snapshot`; modifying the candidate or workload invalidates prior approval.
- **Correctness-first gate:** Speedup is withheld (`null`) unless execution succeeds and `max_abs_error <= atol` against the trusted NumPy/SciPy reference oracle.
- **Execution isolation notice:** The current local runner uses `python -I`, stripped environment variables, `RLIMIT_CPU`/`RLIMIT_FSIZE`, process-group timeout kills, and macOS `sandbox-exec` (network + secret-file deny) or Linux Python-level guards. On macOS, `RLIMIT_AS` is not enforced by the kernel, and Python-level guards on Linux can be bypassed by C extensions/ctypes. **Do not expose this subprocess runner as an unrestricted public multi-tenant execution service** without wrapping workers in hardened OS containers (e.g., Bubblewrap/Docker/gVisor with seccomp and egress disabled).
- **Transport security:** Remote `/mcp/` endpoints must be served over HTTPS and require `Authorization: Bearer <jwt>`.
