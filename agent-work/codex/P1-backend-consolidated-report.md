# AGNES P1 — Backend Correctness & Security Enforcement

**Scope:** G-04 sandbox startup verification, G-05 output/dtype validation, G-06 reference NaN/Inf validation, and G-07 syscall/cgroups v2 enforcement.

## Preflight and baseline

- Original checkout: `D:\codered`, branch `feature/nucleus-sampling-expansion`, HEAD `0551e64e98985ecfc4d265bd79113723f82f6940`. It was dirty with unrelated user and agent work. It did not contain Cycle 4.5A D-1/D-2 commit `3ced7948ebc34f91d3bfd5ffb45b2ccbf01f0489` or Cycle 4.6 commit `33dcc408bc947114605c339fa6c5169643211d47`.
- P1 implementation worktree: `C:\Users\Rehan\AppData\Local\Temp\agnes-p1-backend`, branch `p1-backend-correctness`, based on `33dcc40`. D-1/D-2 and T-6 commit `8fb17f359240c81d64e0553bb4bd254faee7bdb2` are ancestors. The original dirty checkout was left untouched.
- Before P1 edits, the 66 focused startup, runner, sandbox, D-1/D-2, Cycle 4.6 and T-6 tests on the correct base passed. A full suite on the original feature checkout had multiple failures, including runner/API execution failures; that checkout lacked the later worker boundary.
- Final tests ran in the rebuilt backend image with `SANDBOX_OS_ISOLATION=required`, combined role, production environment, Docker’s default seccomp and capabilities. No `--privileged`, `--cap-add`, or seccomp override was used.

## G-04 — Sandbox startup verification

### Root cause and changes

The Cycle 4.6 base already wired verification into API lifespan, the RQ worker entrypoint, and candidate execution. The unnecessary work was duplicate generic probing during startup and before each workload’s exact probe. Startup now performs one profile probe. Candidate execution still requires its exact workload probe, including effective argv, environment, security profile, and resource settings; a configuration-only probe is not accepted as execution proof.

API-only startup requires `RQ_ASYNC=true` and reports execution as delegated. API-only processes cannot execute candidates locally. Worker startup remains fail-closed. Combined mode verifies its local boundary and still requires each candidate’s exact launch probe.

### Files

- `backend/app/engine/sandbox.py`
- `backend/tests/test_g04_sandbox_startup.py`

### Tests and result

These G-04 tests passed:

- `test_required_startup_and_auto_execution_fail_closed`
- `test_disabled_production_is_forbidden_and_local_cannot_execute`
- `test_api_role_requires_queue_and_never_executes_locally`
- `test_worker_and_lifespan_refuse_startup`
- `test_startup_runs_one_profile_probe_and_candidate_entry_has_its_own_exact_probe`
- `test_api_role_startup_reports_delegation_without_local_execution_probe`
- `test_rejected_report_never_claims_isolation`

**Verdict: PASS.**

## G-05 — Empty candidate output and dtype validation

### Root cause and changes

The comparator’s empty-output fast path could return success without applying dtype validity. The dtype rule also accepted float32 or float64 regardless of the operator’s expected dtype, and shape validation only compared candidate shape with reference shape.

The comparator now checks exact output dtype and shape before empty-output success. The runner derives the contract from trusted inputs, including matrix-product dimensions, serialized one-element scalar results, input-shaped operators, FIR length, finite-difference length, and complex128 FFT output. Baseline and candidate use the same comparator and contract. Unsupported/object/structured/integer/boolean outputs cannot pass a floating or complex contract. Malformed worker output remains rejected.

### Files

- `backend/app/engine/verification/comparator.py`
- `backend/app/engine/runner.py`
- `backend/app/engine/schemas/__init__.py`
- `backend/tests/test_p1_output_reference_validation.py`

### Tests and result

The new regression module passed 16 cases covering valid empty output, wrong empty and non-empty dtypes, object dtype, shape-contract mismatch, malformed output, FFT dtype/shape, and invalid reference/candidate NaN, positive infinity, and negative infinity.

**Verdict: PASS.**

## G-06 — Reference NaN/Inf validation

### Root cause and changes

The old comparator checked candidate finiteness but did not independently validate reference output. An invalid oracle could therefore be treated as a valid comparison input.

Reference and candidate finiteness are now checked independently before tolerance or empty-output handling. Invalid reference output always rejects verification, even when candidate values match it. Case reports expose `reference_has_nan` and `reference_has_inf`; candidate flags remain separate.

### Files

- `backend/app/engine/verification/comparator.py`
- `backend/app/engine/runner.py`
- `backend/app/engine/schemas/__init__.py`
- `backend/tests/test_p1_output_reference_validation.py`

### Tests and result

Parameterized tests cover NaN, +Inf and -Inf in both reference and candidate, including matching invalid arrays and finite candidates against an invalid reference. Large tolerances do not override the finiteness checks.

**Verdict: PASS.**

## G-07 — Syscall filtering and cgroups v2

### Root cause and changes

Cycle 4.6 installed a libseccomp deny filter and per-process RLIMITs, but its worker probe did not assert that the candidate’s effective seccomp mode was active or that the requested RLIMITs matched. Cgroup v2 presence was reported without creating per-job cgroups or configuring controllers.

The real worker probe now requires `/proc/self/status` to report `Seccomp: 2` and verifies exact `RLIMIT_AS`, `RLIMIT_CPU`, `RLIMIT_FSIZE`, and `RLIMIT_NOFILE` values. Real candidate-process tests verify the effective profile and deny mount/unshare, socket/process creation, and UID escalation attempts. Existing Landlock and privilege-separation checks remain in force. Timeout tests verify supervisor timeout and process-group kill behavior.

The run report distinguishes an address-space limit from cgroup memory enforcement: `address_space_limit_enforced` reports RLIMIT_AS, while `memory_limit_enforced` remains false until per-job cgroup enforcement exists. Health and run output report cgroup v2 per-job enforcement as unavailable.

### Default Docker evidence

The rebuilt image, run without privilege or seccomp overrides, reported the restricted worker profile verified. Candidate tests observed UID/GID 65534, zero CapEff/CapPrm/CapBnd/CapAmb, `NoNewPrivs=1`, and `Seccomp=2`. The worker read back exact configured RLIMITs; mount, namespace, socket, fork, and escalation attempts were denied.

Cgroup observations:

- Unified cgroup v2 exists; available controllers include `cpu`, `memory`, and `pids`.
- `/proc/self/cgroup` reported `0::/`.
- `/sys/fs/cgroup` was mounted read-only; `os.access(..., W_OK)` was false and `cgroup.subtree_control` was empty.
- No per-job cgroup is created. `cgroup_v2_per_job_enforcement_available` is explicitly false with reason `per_job_cgroups_not_implemented_or_verified`.
- CPU RLIMIT and supervisor wall timeout are verified; process creation is denied by seccomp. RLIMIT_AS is only an address-space cap. Aggregate resource isolation among concurrent workers is not established.

### Files

- `backend/app/engine/worker_security.py`
- `backend/app/engine/sandbox.py`
- `backend/app/engine/runner.py`
- `backend/app/api/router.py`
- `backend/tests/test_cycle46_privilege_boundary.py`
- `backend/tests/test_engine.py`
- `backend/tests/test_g04_sandbox_startup.py`

### Deployment requirement and remaining limitation

Per-job cgroup enforcement requires a unified cgroup v2 subtree delegated writable to the service/container. The service must be able to create/remove child cgroups and write each job’s `cgroup.procs`, `cpu.max`, `memory.max`, and `pids.max`. The parent must enable and delegate `cpu`, `memory`, and `pids` through `cgroup.subtree_control`, and the runtime must allow moving the worker into its new job cgroup. Exposing `/sys/fs/cgroup` or listing controllers is insufficient. Render/PaaS support for this delegation has not been verified.

**Verdict: FAIL for per-job cgroup resource isolation.** Seccomp, privilege separation, Landlock, process denial, CPU/address-space limits, and wall timeout were verified. Aggregate concurrent-worker resource protection remains unavailable.

## Overall verification

The focused G-04–G-07, D-1/D-2, Cycle 4.6 and T-6 suite collected and passed **86 tests**. The full backend suite collected and passed **263 tests**. Both used the default Docker security profile; the full run used host networking only to reach local Postgres, while candidate worker socket syscalls remained denied.

## Commit

Branch: `p1-backend-correctness`

Commit: `9e9ba72fdc173b2ec39f35102223fcd9513d7db8`

Commit is local; no push or deployment was performed.
