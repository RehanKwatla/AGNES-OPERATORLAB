# Cycle 4.6 — privilege separation and production isolation

## Scope and preflight

This remediation is limited to A-1 and A-2. A-3 remains a separate provider-provisioning dependency.

- Base/release checkout: `release/g01-production-sync`, HEAD `8fb17f359240c81d64e0553bb4bd254faee7bdb2`.
- D-1/D-2 commit `3ced7948ebc34f91d3bfd5ffb45b2ccbf01f0489` is an ancestor of this base.
- T-6 commit `8fb17f359240c81d64e0553bb4bd254faee7bdb2` is the base itself.
- Implementation branch: `cycle4.6-privilege-separation`, based on that release HEAD. The Nucleus feature checkout and its dirty worktree were not changed.
- Trae’s acceptance report: `agent-work/trae/cycle4.5d/ACCEPTANCE-REPORT.md` in the feature checkout. It recorded default Docker Profile A failing Bubblewrap namespace creation (`permission_denied`, rc=1). Privileged Profile B needed SYS_ADMIN/NET_ADMIN and unconfined seccomp; candidate UID was 0 with `CapEff=0xa82435fb`, and mount and unshare probes returned 0. This is the failing evidence addressed here.
- No remote Render deployment or real cloud execution provider was available for this verification. These results are local Docker results only.

## Root causes

### A-1

The existing execution design required Bubblewrap namespaces. The documented default Docker/PaaS restrictions deny that namespace setup, so a candidate could not execute. The former local probe measured Bubblewrap namespace creation and therefore could not establish an alternative boundary.

### A-2

The privileged local configuration made the application process and candidate worker run as UID 0 and retained powerful capabilities. Namespace isolation therefore depended on dangerous container grants rather than enforcing an unprivileged candidate identity. Python monkeypatch restrictions were also not an OS security boundary.

## Implemented boundary

Candidate execution now uses a separate Python worker. Before candidate code is loaded, the child:

1. Applies memory, CPU, file-size, and descriptor limits.
2. Sets `PR_SET_NO_NEW_PRIVS`.
3. Enforces a Landlock filesystem allowlist: runtime/library paths and the job are readable; only that job’s `worker-tmp` is writable. No host secret, Docker socket, or sibling workspace path is granted.
4. Drops every capability from the bounding set, clears supplementary groups, then transitions real/effective/saved GID and UID to 65534.
5. Installs a libseccomp deny filter for mount and namespace operations, process creation, networking and Unix sockets, privilege changes, process inspection, kernel interfaces, and related escape paths.
6. Runs with a sanitized environment and no inherited descriptors beyond standard streams. The probe audits capability sets, UID/GID, no-new-privileges, sensitive paths, mount/unshare/socket denial, and descriptors.

The supervisor retains the T-6 host timing and validates complete worker output. The candidate cannot write the trusted timing record: measurement records remain supervisor memory and the worker’s stdout is parsed only as an untrusted result payload. A malformed payload, nonzero exit, timeout, or incomplete sample set yields no accepted measurement. No benchmark record is persisted to the candidate’s workspace.

Probe and execution use the same executable/argv prefix, environment, resource limits, pre-exec security setup, workdir, and workload fingerprint. Cache fingerprinting includes the runtime binary identity, profile source and seccomp library identity, process/kernel privilege context, environment, workload, and resource settings. Any failure to establish Landlock, seccomp, or UID/GID transition is fail-closed.

This is host-kernel/container isolation, not a VM or separate kernel. The service supervisor starts with the container’s ordinary default capabilities so it can perform the UID/GID transition and drop capabilities; candidates run as 65534 with all capability sets empty. Docker’s default seccomp remains enabled.

## Files changed

- `backend/app/engine/worker_security.py` — Landlock, seccomp, no-new-privileges, capability drop, UID/GID transition, and security probe.
- `backend/app/engine/sandbox.py` — worker setup, immutable job workspace, per-worker scratch, shared probe/execution configuration, failure handling, and host-owned T-6 measurements.
- `backend/app/engine/isolation.py` — exact effective-profile probe and complete fingerprinted verification cache.
- `backend/app/api/router.py` — report profile, candidate UID/capability status, and required primitives in health response.
- `backend/Dockerfile` — replace Bubblewrap package dependency with libseccomp; no privileged Docker flags added.
- `render.yaml` — document default-capability requirements and fail-closed profile behavior; no production service was changed.
- `backend/tests/test_cycle46_privilege_boundary.py` — real-process adversarial regression coverage.
- `backend/tests/test_cycle45_config_integrity.py`, `test_phase9_bwrap_sandbox.py`, `test_phase10_isolation_hardening.py`, `test_engine.py`, `test_t6_trusted_measurements.py`, `test_g04_sandbox_startup.py` — migrate existing coverage to the new profile and preserve D-1/D-2/T-6 behavior.

## Adversarial and verification evidence

Built `agnes-cycle46-prod:local` from the updated `backend/Dockerfile`. Directly ran the built image without a source mount, extra capabilities, `--privileged`, or seccomp overrides, with `SANDBOX_OS_ISOLATION=required`, `SANDBOX_SERVICE_ROLE=combined`, and `ENVIRONMENT=production`. Health profile output reported:

- backend `landlock-seccomp-dropuid-v1`
- Landlock available: true
- libseccomp available: true
- candidate UID: 65534
- candidate capabilities: `dropped_all`
- profile verification: `verified`, return code 0
- execution available: true

The default-Docker adversarial tests exercise real candidate workers and assert:

- UID/GID 65534; effective, permitted, bounding, and ambient capability sets all zero; NoNewPrivs=1.
- Raw mount and unshare return EPERM; socket creation, fork, and UID escalation are denied.
- Host secrets, `/proc/1/environ`, Docker socket, host paths, and a sibling workspace record cannot be opened.
- Candidate workspace writes are denied while its own worker scratch directory is writable.
- Candidate attempts to overwrite its own record do not alter supervisor measurement data.
- Missing isolation primitives and worker setup failure fail closed with no trusted samples.
- Probe and execution share the effective prefix, environment, and profile.

The T-6 reproduction in the default Docker profile accepted honest host measurements (5 samples; median 0.324996161 seconds in the recorded run). A candidate-created metrics-file attempt left the forged file absent and accepted only host measurements (5 samples; median 0.325252224 seconds). A fabricated JSON timing payload was rejected as invalid worker output and produced zero trusted samples. These are observed process-wall measurements, not speedup claims; runtime values are environment-specific.

Full backend suite: `docker run --rm --network host --mount "type=bind,source=<worktree>/backend,target=/app" --workdir /app -e PYTHONPATH=/app -e SANDBOX_OS_ISOLATION=required -e SANDBOX_SERVICE_ROLE=combined -e ENVIRONMENT=production --entrypoint python agnes-cycle46-prod:local -m pytest -q` completed at 100% with no failures. The test container used Docker’s default seccomp and capabilities (no `--privileged`, `--cap-add`, or `seccomp=unconfined`). `--network host` was used only to reach the local Postgres test service; the candidate worker itself is denied all socket syscalls. The test suite collected and passed 243 tests.

An initial full-suite invocation mounted the repository root at `/app`, so database fixtures could not find `alembic.ini` (15 setup errors, unrelated to code). It was corrected to mount `backend` at `/app`; the complete run then passed. This report records the corrected invocation.

## A-1 verdict: PASS for the documented default Docker profile; live PaaS unverified

The built production image and full tests establish that this profile works under default local Docker restrictions without namespace privileges, privileged mode, or disabling seccomp. The design no longer requires Bubblewrap or namespace creation. A live Render host was not tested. If that host blocks Landlock, libseccomp, or the supervisor’s normal UID/capability transition, startup and execution fail closed. Confirm the deployed host with the new health profile before claiming production deployment parity.

## A-2 verdict: PASS in the tested Docker worker boundary; independent review still required

Real worker tests demonstrate non-root execution, empty capability sets, no-new-privileges, denied mount/unshare/socket/fork/UID escalation, restricted filesystem access, no Docker socket, and no cross-workspace access. T-6 remains host-owned and forged timing payloads are rejected. This is ready for independent adversarial review, but it is not a separate-kernel VM boundary and does not establish cloud-provider isolation.

## A-3 and remaining limitations

A-3 remains **NOT IMPLEMENTED / NOT PROVISIONED**. There is no cloud execution provider. This work does not make provider-isolated execution production-ready. Landlock and seccomp availability varies by kernel/architecture; unsupported hosts must be rejected rather than downgraded. The container shares its host kernel, and actual Render behavior must be measured on the deployed service before release parity is claimed.

## Rollback

Revert the Cycle 4.6 commit on the isolated branch to restore the prior code. Do not restore the previous privileged Docker configuration to claim a successful rollback: that configuration reproduces A-2. Any rollback deployment should disable candidate execution until a reviewed isolation implementation is available. No production deployment was made by this task.

## Commit

The final implementation commit is recorded in the task completion response.
