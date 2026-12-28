# P1 G-07 — Syscall filtering and cgroups v2

## Root cause

Cycle 4.6 installed a libseccomp deny filter and per-process RLIMITs, but the worker probe did not assert that the candidate’s effective seccomp mode was active or that the requested RLIMIT values matched. The health response exposed cgroup v2 presence and directory writability, but there was no per-job cgroup creation or controller configuration. Presence of `cgroup.controllers` was not enforcement evidence.

## Implementation and evidence

The real worker profile probe now requires `/proc/self/status` to report `Seccomp: 2` and checks that effective RLIMIT_AS, RLIMIT_CPU, RLIMIT_FSIZE, and RLIMIT_NOFILE exactly match the settings used by launch. The real-process adversarial tests verify the profile’s UID/GID and empty caps, and attempts to mount/unshare, create sockets/processes, and regain UID are denied. Existing Landlock path and workspace checks remain in place. Timeout tests verify supervisor timeout and kill behavior.

On the rebuilt image, run under default Docker settings with no `--privileged`, `--cap-add`, or seccomp override, the profile probe returned verified. Candidate output verified UID/GID 65534, all CapEff/CapPrm/CapBnd/CapAmb zero, `NoNewPrivs=1`, `Seccomp=2`; an actual worker read back the configured address-space, CPU, file-size and descriptor limits. Fork/process creation attempts returned EPERM. Parent wall-timeout tests passed.

Cgroup observations from that same default profile:

- Unified cgroup v2 exists; `cgroup.controllers` lists `cpu`, `memory`, and `pids` among the controllers.
- `/proc/self/cgroup` reported `0::/`.
- `/sys/fs/cgroup` was mounted read-only (`ro` mount option), `os.access(..., W_OK)` was false, and `cgroup.subtree_control` was empty.
- No per-job cgroup is created. The API and run report explicitly expose `cgroup_v2_per_job_enforcement_available=false` and reason `per_job_cgroups_not_implemented_or_verified`.
- RLIMIT_AS is reported as an address-space cap, not as a cgroup resident-memory limit. `memory_limit_enforced` remains false. CPU RLIMIT and supervisor wall timeout are verified; process creation is denied by seccomp. These controls do not prove aggregate resource isolation between concurrent jobs.

## Files changed

- `backend/app/engine/worker_security.py`: effective seccomp and exact RLIMIT checks in the worker probe.
- `backend/app/engine/sandbox.py`: explicit cgroup controller/writability/per-job status.
- `backend/app/engine/runner.py`: distinguish address-space limit from unavailable cgroup memory enforcement.
- `backend/app/api/router.py`: expose cgroup capability and reason in health output.
- `backend/tests/test_cycle46_privilege_boundary.py`, `test_engine.py`, `test_g04_sandbox_startup.py`: adversarial syscall, resource, and status regressions.

## Tests and results

- G-07 and related sandbox adversarial tests passed in the 86-test focused run.
- Cycle 4.5A configuration-integrity tests passed.
- Cycle 4.6 privilege-boundary tests passed.
- T-6 trusted-measurement tests passed.
- Full backend suite: 263 passed under the default Docker security profile.

## Exact deployment requirement

Per-job cgroup enforcement needs a unified cgroup v2 subtree delegated to the service/container with writable descendant creation/removal and permission to write each job’s `cgroup.procs`, `cpu.max`, `memory.max`, and `pids.max`. The parent must enable and delegate `cpu`, `memory`, and `pids` controllers through `cgroup.subtree_control`. The runtime must mount that delegated subtree writable inside the service and permit moving the worker into a newly created job cgroup. Merely mounting `/sys/fs/cgroup` or exposing controller names is insufficient. No privileged mode or disabled seccomp is requested. Render/PaaS support for this delegation has not been verified.

## Remaining limitation and verdict: FAIL

Syscall filtering, privilege separation, Landlock, process denial, per-process CPU/address-space limits, and wall-timeout behavior are verified. Per-job cgroup resource isolation is not implemented and cannot be configured in the tested default Docker profile. Concurrent-worker aggregate resource protection is therefore not established. G-07 remains FAIL until delegated cgroup support is implemented and tested on the target deployment; no cgroup enforcement claim is made.
