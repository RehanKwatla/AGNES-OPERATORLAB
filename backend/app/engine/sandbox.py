import hashlib
import json
import logging
import os
import math
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.engine.isolation import IsolationVerification, SandboxUnavailable, probe_restricted_worker
from app.engine import worker_security

logger = logging.getLogger("operatorlab.sandbox")

# The worker is a separate interpreter. It does not import the FastAPI application,
# so database URLs and Agnes keys loaded by the parent are not on its module path.
HARNESS = textwrap.dedent(
    '''
    import json
    import sys
    import types
    from pathlib import Path

    import numpy as np
    from scipy import sparse

    def to_dense(value):
        if hasattr(value, "toarray"):
            value = value.toarray()
        return np.ascontiguousarray(np.asarray(value))

    def load_function(path, name):
        module = types.ModuleType("operatorlab_candidate")
        module.__file__ = path
        source = Path(path).read_bytes()
        exec(compile(source, path, "exec"), module.__dict__)
        function = getattr(module, name, None)
        if not callable(function):
            raise RuntimeError(f"Candidate module has no callable {name}.")
        return function

    def reference_csr(left, right):
        return left @ right

    def reference_dense(left, right):
        return left @ right

    def reference_vector(left, right):
        return np.dot(np.asarray(left), np.asarray(right))

    def reference_layer_norm(values, eps):
        values = np.asarray(values)
        mean = np.mean(values)
        variance = np.mean((values - mean) ** 2)
        return (values - mean) / np.sqrt(variance + np.asarray(eps))

    def reference_reduction(values, _unused):
        return np.asarray(np.sum(np.asarray(values)))

    def reference_scan(values, _unused):
        return np.asarray(np.cumsum(np.asarray(values)))

    def reference_fft(values, _unused):
        return np.asarray(np.fft.fft(np.asarray(values)))

    def reference_fir(signal, kernel):
        return np.asarray(np.convolve(np.asarray(signal), np.asarray(kernel), mode="same"))

    def reference_fd(values, _unused):
        arr = np.asarray(values)
        return (arr[2:] - arr[:-2]) * 0.5

    def main():
        job = json.loads(Path("job.json").read_text())
        payload = np.load(job["input_path"])
        if job["matrix_format"] == "csr":
            left = sparse.csr_matrix((payload["a_data"], payload["a_indices"], payload["a_indptr"]), shape=tuple(payload["a_shape"]))
            right = sparse.csr_matrix((payload["b_data"], payload["b_indices"], payload["b_indptr"]), shape=tuple(payload["b_shape"]))
        else:
            left = payload["a"]
            right = payload["b"]
        if job["role"] == "reference":
            if job["matrix_format"] == "csr":
                function = reference_csr
            elif job["matrix_format"] == "vector":
                function = reference_vector
            elif job["matrix_format"] == "layer-norm":
                function = reference_layer_norm
            elif job["matrix_format"] == "reduction":
                function = reference_reduction
            elif job["matrix_format"] == "scan":
                function = reference_scan
            elif job["matrix_format"] == "fft":
                function = reference_fft
            elif job["matrix_format"] == "fir":
                function = reference_fir
            elif job["matrix_format"] == "fd":
                function = reference_fd
            else:
                function = reference_dense
        else:
            function = load_function(job["source_path"], job["entry_point"])
        output = to_dense(function(left, right))
        # stdout is an untrusted result channel. The host supervisor validates
        # the complete NPY payload and never accepts child-reported timing.
        np.save(sys.stdout.buffer, output, allow_pickle=False)
        sys.stdout.buffer.flush()

    if __name__ == "__main__":
        try:
            main()
        except Exception as exc:
            try:
                Path("worker_error.txt").write_text(type(exc).__name__ + ": " + str(exc))
            except OSError:
                pass
            raise
    '''
)

SECRET_ENV_NAMES = (
    "AGNES_API_KEY",
    "DATABASE_URL",
    "JWT_SECRET",
    "REDIS_URL",
    "SEED_USER_PASSWORD",
    "POSTGRES_PASSWORD",
)


@dataclass
class WorkerResult:
    returncode: int | None
    stdout: str
    stderr: str
    samples: list[float]
    warmup: int
    peak_tracemalloc: int | None
    ru_maxrss: int | None
    shape: list[int] | None
    dtype: str | None
    nbytes: int | None
    output_path: Path | None
    timed_out: bool
    consistent: bool | None
    resource_limits: dict[str, str]
    sandbox: str
    output_bytes: bytes | None = None
    measurement_id: str | None = None
    measurement_method: str = "host_wall_process"
    measurement_verified: bool = False
    measurement_record_sha256: str | None = None
    measurement_record: dict | None = None
    measurement_status: str = "UNVERIFIED"
    resource_usage_samples: list[dict[str, float | int]] | None = None


def _measurement_record_digest(record: dict) -> str:
    return hashlib.sha256(
        json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def validate_worker_measurement(result: WorkerResult) -> bool:
    """Validate parent-issued measurement provenance before runner publication."""
    record = result.measurement_record
    if (
        not result.measurement_verified
        or result.measurement_status != "MEASUREMENT_VERIFIED"
        or not isinstance(record, dict)
    ):
        return False
    if result.measurement_record_sha256 != _measurement_record_digest(record):
        return False
    if record.get("measurement_id") != result.measurement_id:
        return False
    if (
        not isinstance(record.get("execution_identity"), str)
        or len(record["execution_identity"]) != 32
        or not isinstance(record.get("worker_pid"), int)
        or record["worker_pid"] <= 0
        or not isinstance(record.get("host_identity"), str)
        or len(record["host_identity"]) != 64
        or record.get("resource_accounting_method") != "wait4_rusage"
        or record.get("resource_accounting_scope") != "worker_process"
    ):
        return False
    if record.get("method") != "host_wall_process" or result.measurement_method != "host_wall_process":
        return False
    if record.get("sandbox_verified") is not True or record.get("sandbox") != result.sandbox:
        return False
    if record.get("failure") is not None or record.get("returncode") != 0 or record.get("timed_out") is not False:
        return False
    sample_ns = record.get("sample_ns")
    requested = record.get("requested_samples")
    if not isinstance(sample_ns, list) or not isinstance(requested, int) or len(sample_ns) != requested or requested < 1:
        return False
    if any(not isinstance(value, int) or isinstance(value, bool) or value <= 0 for value in sample_ns):
        return False
    expected = [value / 1_000_000_000 for value in sample_ns]
    if result.samples != expected:
        return False
    usage = record.get("resource_usage_samples")
    if not isinstance(usage, list) or len(usage) != requested:
        return False
    for item in usage:
        if not isinstance(item, dict):
            return False
        user = item.get("user_cpu_seconds")
        system = item.get("system_cpu_seconds")
        peak = item.get("peak_rss_bytes")
        if (
            not isinstance(user, (int, float)) or isinstance(user, bool)
            or not math.isfinite(user) or user < 0
            or not isinstance(system, (int, float)) or isinstance(system, bool)
            or not math.isfinite(system) or system < 0
            or not isinstance(peak, int) or isinstance(peak, bool) or peak < 0
        ):
            return False
    if result.resource_usage_samples != usage:
        return False
    if result.returncode != 0 or result.timed_out or result.output_bytes is None:
        return False
    if record.get("output_sha256") != hashlib.sha256(result.output_bytes).hexdigest():
        return False
    return True


def _wait4_worker(process: subprocess.Popen, timeout_seconds: float):
    """Reap one trusted worker and collect kernel-attributed child usage."""
    if not sys.platform.startswith("linux") or not hasattr(os, "wait4"):
        raise RuntimeError("trusted_wait4_resource_accounting_unavailable")
    deadline = time.monotonic() + timeout_seconds
    timed_out = False
    while True:
        try:
            pid, status, usage = os.wait4(process.pid, os.WNOHANG)
        except InterruptedError:
            continue
        if pid == process.pid:
            process.returncode = os.waitstatus_to_exitcode(status)
            return process.returncode, usage, timed_out
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            timed_out = True
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            while True:
                try:
                    _pid, status, usage = os.wait4(process.pid, 0)
                    process.returncode = os.waitstatus_to_exitcode(status)
                    return process.returncode, usage, timed_out
                except InterruptedError:
                    continue
        time.sleep(min(0.005, remaining))


def _cap_limit(resource_id: int, value: int) -> str:
    _soft, hard = resource.getrlimit(resource_id)
    infinity = resource.RLIM_INFINITY
    target = min(value, hard) if hard != infinity else value
    attempts = ((target, hard), (target, infinity))
    last_error = "unapplied"
    for current, ceiling in attempts:
        try:
            resource.setrlimit(resource_id, (current, ceiling))
            applied, _ceiling = resource.getrlimit(resource_id)
            return str(int(applied))
        except (ValueError, OSError, OverflowError) as exc:
            last_error = f"unapplied:{type(exc).__name__}: {exc}"
    return last_error


def _limits(memory_bytes: int, cpu_seconds: int, file_bytes: int, workdir: Path, nofile: int = 256):
    limits_path = workdir / "limits.txt"
    fd = os.open(str(limits_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    return fd


def _child_env(workdir: Path) -> dict[str, str]:
    tmp_dir = str(workdir / "worker-tmp")
    env = {
        "PATH": f"{Path(sys.executable).parent}:/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
        "TMPDIR": tmp_dir,
        "HOME": tmp_dir,
        "MPLCONFIGDIR": tmp_dir,
    }
    return env


def _setting(name: str) -> str:
    from app.config import get_settings
    return str(getattr(get_settings(), name)).strip().lower()


def _isolation_policy() -> str:
    policy = os.environ.get("SANDBOX_OS_ISOLATION", "").strip().lower() or _setting("sandbox_os_isolation")
    if policy not in {"required", "auto", "disabled"}:
        raise SandboxUnavailable("invalid_policy")
    environment = os.environ.get("ENVIRONMENT", "").strip().lower() or _setting("environment")
    if policy == "disabled" and (
        environment not in {"local", "test", "testing"} or os.environ.get("RENDER", "").lower() == "true"
    ):
        raise SandboxUnavailable("disabled_policy_forbidden")
    return policy


def service_role() -> str:
    role = os.environ.get("SANDBOX_SERVICE_ROLE", "").strip().lower() or _setting("sandbox_service_role")
    if role not in {"combined", "api", "worker"}:
        raise SandboxUnavailable("invalid_service_role")
    return role


def local_verification() -> IsolationVerification:
    if not sys.platform.startswith("linux"):
        return IsolationVerification("unavailable", "unsupported_platform")
    probe_root = Path(tempfile.mkdtemp(prefix=f"agnes-worker-probe-{os.geteuid()}-"))
    try:
        (probe_root / "harness.py").write_text("pass", encoding="utf-8")
        _prepare_worker_workspace(probe_root)
        return _verify_worker_configuration(
            probe_root,
            probe_root / "harness.py",
            workload_fingerprint=_workload_fingerprint(probe_root),
            memory_bytes=512 * 1024 * 1024,
            cpu_seconds=5,
            file_bytes=1024 * 1024,
            nofile=64,
        )
    except (OSError, RuntimeError) as exc:
        return IsolationVerification("unavailable", f"security_profile_setup_failed:{type(exc).__name__}")
    finally:
        shutil.rmtree(probe_root, ignore_errors=True)


def sandbox_capabilities(
    *, role: str | None = None, verification: IsolationVerification | None = None
) -> dict[str, object]:
    """Report the exact local privilege profile, not remote provider readiness."""
    policy = _isolation_policy()
    role = role or service_role()
    if verification is None:
        verification = (
            IsolationVerification("unverified", "delegated_to_worker")
            if role == "api" else local_verification()
        )
    available = policy != "disabled" and role != "api" and verification.status == "verified"
    cgroup_v2 = Path("/sys/fs/cgroup/cgroup.controllers").exists() if sys.platform.startswith("linux") else False
    controller_file = Path("/sys/fs/cgroup/cgroup.controllers")
    try:
        controllers = sorted(controller_file.read_text(encoding="ascii").split()) if cgroup_v2 else []
    except OSError:
        controllers = []
    cgroup_writable = cgroup_v2 and os.access("/sys/fs/cgroup", os.W_OK)
    return {
        "platform": sys.platform, "policy": policy, "role": role,
        "backend": worker_security.PROFILE_NAME if available else "os-isolation-unavailable",
        "landlock_available": worker_security.landlock_available(),
        "seccomp_library_available": worker_security.seccomp_library_available(),
        "candidate_uid": worker_security.TARGET_UID,
        "candidate_capabilities": "dropped_all",
        "seccomp_filter": "deny_privilege_namespace_network_process_creation",
        "verification": verification.as_dict(),
        "execution_available": None if role == "api" else available,
        "cgroup_v2_available": cgroup_v2,
        "cgroup_v2_writable": cgroup_writable,
        "cgroup_v2_controllers": controllers,
        "cgroup_v2_per_job_enforcement_available": False,
        "cgroup_v2_per_job_enforcement_reason": "per_job_cgroups_not_implemented_or_verified",
    }


def require_sandbox() -> str:
    policy = _isolation_policy()
    if service_role() == "api":
        raise SandboxUnavailable("execution_delegated_to_worker")
    if policy == "disabled":
        raise SandboxUnavailable("isolation_disabled")
    verification = local_verification()
    if verification.status != "verified":
        raise SandboxUnavailable(verification.reason, verification.returncode)
    return worker_security.PROFILE_NAME


def verify_sandbox_startup(*, role: str | None = None) -> dict[str, object]:
    policy = _isolation_policy()
    role = role or service_role()
    if role == "api":
        from app.config import get_settings
        if not get_settings().rq_async:
            raise RuntimeError("API-only sandbox role requires RQ_ASYNC=true.")
        return sandbox_capabilities(
            role=role,
            verification=IsolationVerification("unverified", "delegated_to_worker"),
        )
    # One startup probe proves the configured worker profile is installable.
    # Candidate launches still run their workload-specific D-1 probe below.
    verification = local_verification()
    caps = sandbox_capabilities(role=role, verification=verification)
    if policy == "required" or role == "worker":
        if verification.status != "verified":
            raise RuntimeError(f"SANDBOX_OS_ISOLATION={policy}: {verification.reason}")
    logger.info("sandbox_startup policy=%s role=%s status=%s", policy, role, caps["verification"]["status"])
    return caps


def _read_capped(path: Path, limit: int = 16384) -> str:
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        return handle.read(limit + 1)


def sandbox_backend() -> str:
    if _isolation_policy() == "disabled" or service_role() == "api":
        return "os-isolation-unavailable"
    return worker_security.PROFILE_NAME if local_verification().status == "verified" else "os-isolation-unavailable"


def _prepare_worker_workspace(workdir: Path) -> Path:
    """Make one job readable but immutable, with a private writable scratch dir."""
    workdir = workdir.resolve()
    scratch = workdir / "worker-tmp"
    if scratch.exists():
        shutil.rmtree(scratch)
    scratch.mkdir(mode=0o700)
    os.chown(scratch, worker_security.TARGET_UID, worker_security.TARGET_GID)
    os.chmod(scratch, 0o700)
    for path in workdir.iterdir():
        if path == scratch or path.is_symlink():
            continue
        if path.is_file():
            os.chmod(path, 0o444)
        elif path.is_dir():
            os.chmod(path, 0o555)
    os.chmod(workdir, 0o755)
    return scratch


def _verify_worker_configuration(
    workdir: Path,
    harness_path: Path,
    *,
    workload_fingerprint: str,
    memory_bytes: int,
    cpu_seconds: int,
    file_bytes: int = 32 * 1024 * 1024,
    nofile: int = 256,
) -> IsolationVerification:
    scratch = workdir / "worker-tmp"
    child_env = _child_env(workdir)
    execution_payload = "exec(compile(open('harness.py','rb').read(),'harness.py','exec'), {'__name__':'__main__'})"
    prefix = [sys.executable, "-I", "-c"]
    execution_argv = [*prefix, execution_payload]
    probe_argv = [
        *prefix,
        worker_security.probe_payload(
            memory_bytes=memory_bytes,
            cpu_seconds=cpu_seconds,
            file_bytes=file_bytes,
            nofile=nofile,
        ),
    ]
    limits_fd = _limits(memory_bytes, cpu_seconds, file_bytes, workdir, nofile)
    try:
        preexec = worker_security.make_preexec(
            workdir,
            scratch,
            memory_bytes=memory_bytes,
            cpu_seconds=cpu_seconds,
            file_bytes=file_bytes,
            nofile=nofile,
            limits_fd=limits_fd,
        )
        context = (
            str(workdir.resolve()), _isolation_policy(), service_role(), workload_fingerprint,
            memory_bytes, cpu_seconds, file_bytes, nofile, worker_security.security_profile_identity(),
        )
        result = probe_restricted_worker(
            sys.executable,
            execution_argv=execution_argv,
            probe_argv=probe_argv,
            env=child_env,
            context=context,
            preexec_fn=preexec,
            pass_fds=(limits_fd,),
        )
    finally:
        os.close(limits_fd)
    if _workload_fingerprint(workdir) != workload_fingerprint:
        return IsolationVerification("unavailable", "workload_changed_during_probe")
    return result


def _workload_fingerprint(workdir: Path) -> str:
    """Bind cached evidence to the actual files mounted for this execution."""
    import hashlib

    digest = hashlib.sha256()
    for path in sorted(workdir.iterdir(), key=lambda item: item.name):
        if (
            path.name in {"limits.txt", "stderr.txt", "worker_error.txt"}
            or path.name.startswith("stdout-")
            or path.name.startswith("stderr-")
        ):
            continue
        if path.name.endswith(("_output.npy", "_metrics.json")):
            continue
        if path.is_symlink() or not path.is_file():
            continue
        digest.update(path.name.encode("utf-8", errors="surrogateescape"))
        digest.update(b"\0")
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def _command(
    workdir: Path,
    harness_path: Path,
    *,
    execution_context: tuple[object, ...] = (),
) -> tuple[list[str], str, dict[str, str], str]:
    # The only proof accepted for an actual candidate is the following probe
    # built from this workload's exact environment, argv and resource profile.
    policy = _isolation_policy()
    if service_role() == "api":
        raise SandboxUnavailable("execution_delegated_to_worker")
    if policy == "disabled":
        raise SandboxUnavailable("isolation_disabled")
    backend = worker_security.PROFILE_NAME
    child_env = _child_env(workdir)
    workload_fingerprint = _workload_fingerprint(workdir)
    resource_context = execution_context or (512 * 1024 * 1024, 31, 32 * 1024 * 1024, 256)
    verification = _verify_worker_configuration(
        workdir,
        harness_path,
        workload_fingerprint=workload_fingerprint,
        memory_bytes=int(resource_context[0]),
        cpu_seconds=int(resource_context[1]),
        file_bytes=int(resource_context[2]),
        nofile=int(resource_context[3]),
    )
    if verification.status != "verified":
        raise SandboxUnavailable(verification.reason, verification.returncode)
    runpy_payload = "exec(compile(open('harness.py','rb').read(),'harness.py','exec'), {'__name__':'__main__'})"
    command = [sys.executable, "-I", "-c", runpy_payload]
    return command, backend, child_env, workload_fingerprint


def _truncate(text: str, limit: int = 16384) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\nâ€¦[truncated]"


def _sanitize(text: str, workdir: Path) -> str:
    cleaned = text.replace(str(workdir), "<workdir>")
    for name in SECRET_ENV_NAMES:
        secret = os.environ.get(name)
        if secret:
            cleaned = cleaned.replace(secret, f"<redacted:{name}>")
    return _truncate(cleaned)


def run_worker(
    *,
    workdir: Path,
    role: str,
    matrix_format: str,
    entry_point: str,
    source: str | None,
    input_path: Path,
    warmup: int,
    samples: int,
    timeout_seconds: float,
    memory_bytes: int,
) -> WorkerResult:
    workdir.mkdir(parents=True, exist_ok=True)
    error_file = workdir / "worker_error.txt"
    if error_file.exists():
        error_file.unlink()
    harness_path = workdir / "harness.py"
    harness_path.write_text(HARNESS)
    source_path = None
    if source is not None:
        source_path = workdir / f"{role}_impl.py"
        source_path.write_text(source)
    job = {
        "role": role,
        "matrix_format": matrix_format,
        "entry_point": entry_point,
        "source_path": None if source_path is None else source_path.name,
        "input_path": input_path.name,
    }
    (workdir / "job.json").write_text(json.dumps(job))
    scratch = _prepare_worker_workspace(workdir)
    measurement_id = uuid.uuid4().hex
    execution_identity = uuid.uuid4().hex
    stdout_path = workdir / f"stdout-{execution_identity}.npy"
    stderr_path = workdir / f"stderr-{execution_identity}.txt"
    requested_samples = 1 if role == "reference" else int(samples)
    warmup_count = 0 if role == "reference" else int(warmup)
    resource_context = (memory_bytes, max(1, int(timeout_seconds) + 1), 32 * 1024 * 1024, 256)
    command, sandbox, child_env, workload_fingerprint = _command(
        workdir,
        harness_path,
        execution_context=resource_context,
    )
    measured_ns: list[int] = []
    resource_usage_samples: list[dict[str, float | int]] = []
    outputs = []
    stderr = ""
    failure: str | None = None
    timed_out = False
    final_returncode: int | None = None
    worker_pid: int | None = None
    iterations = [(False, index) for index in range(warmup_count)] + [
        (True, index) for index in range(requested_samples)
    ]

    for is_measured, _index in iterations:
        limits_fd = None
        try:
            limits_fd = _limits(
                memory_bytes,
                max(1, int(timeout_seconds) + 1),
                32 * 1024 * 1024,
                workdir,
            )
            preexec = worker_security.make_preexec(
                workdir,
                scratch,
                memory_bytes=memory_bytes,
                cpu_seconds=max(1, int(timeout_seconds) + 1),
                file_bytes=32 * 1024 * 1024,
                nofile=256,
                limits_fd=limits_fd,
            )
            if _workload_fingerprint(workdir) != workload_fingerprint:
                failure = "workload_changed_before_launch"
                break
            popen_kwargs = {
                "cwd": str(workdir),
                "env": child_env,
                "text": False,
                "start_new_session": True,
                "preexec_fn": preexec,
                "pass_fds": (limits_fd,),
            }
            with stdout_path.open("wb") as stdout_handle, stderr_path.open("wb") as stderr_handle:
                os.chmod(stdout_path, 0o600)
                os.chmod(stderr_path, 0o600)
                popen_kwargs["stdout"] = stdout_handle
                popen_kwargs["stderr"] = stderr_handle
                started_ns = time.perf_counter_ns()
                try:
                    process = subprocess.Popen(command, **popen_kwargs)
                    worker_pid = process.pid
                except (OSError, subprocess.SubprocessError) as exc:
                    failure = f"worker_launch_failed:{type(exc).__name__}"
                    break
                final_returncode, wait_usage, timed_out = _wait4_worker(process, timeout_seconds)
                finished_ns = time.perf_counter_ns()
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            failure = f"worker_security_setup_failed:{type(exc).__name__}"
            break
        finally:
            if limits_fd is not None:
                os.close(limits_fd)

        stderr = _sanitize(_read_capped(stderr_path), workdir)
        if timed_out:
            failure = "worker_timeout"
            break
        if final_returncode != 0:
            failure = f"worker_exit_{final_returncode}"
            break
        try:
            output_bytes, output_array = _load_worker_output(stdout_path)
        except Exception as exc:
            failure = f"invalid_worker_output:{type(exc).__name__}"
            break
        if is_measured:
            elapsed_ns = finished_ns - started_ns
            if elapsed_ns <= 0:
                failure = "invalid_host_measurement"
                break
            measured_ns.append(elapsed_ns)
            resource_usage_samples.append({
                "user_cpu_seconds": float(wait_usage.ru_utime),
                "system_cpu_seconds": float(wait_usage.ru_stime),
                "peak_rss_bytes": int(wait_usage.ru_maxrss) * 1024,
            })
            outputs.append(output_array)

    measurement_verified = (
        failure is None
        and len(measured_ns) == requested_samples
        and len(resource_usage_samples) == requested_samples
        and len(outputs) == requested_samples
        and all(value > 0 for value in measured_ns)
    )
    consistent = None
    output_bytes = None
    shape = dtype = nbytes = None
    if outputs:
        first = outputs[0]
        consistent = all(
            value.shape == first.shape
            and value.dtype == first.dtype
            and np.array_equal(value, first, equal_nan=True)
            for value in outputs[1:]
        )
        last_bytes, last_array = _load_worker_output(stdout_path)
        output_bytes = last_bytes
        shape = list(last_array.shape)
        dtype = str(last_array.dtype)
        nbytes = int(last_array.nbytes)
    if failure:
        stderr = _sanitize(stderr + "\nmeasurement rejected: " + failure, workdir)
        measurement_verified = False
        measured_ns = []
        resource_usage_samples = []
        outputs = []
        output_bytes = None
        shape = dtype = nbytes = None
        consistent = None

    source_digest = hashlib.sha256((source or "<trusted-reference>").encode("utf-8")).hexdigest()
    input_digest = hashlib.sha256(input_path.read_bytes()).hexdigest()
    output_digest = None if output_bytes is None else hashlib.sha256(output_bytes).hexdigest()
    record = {
        "measurement_id": measurement_id,
        "execution_identity": execution_identity,
        "worker_pid": worker_pid,
        "host_identity": hashlib.sha256(
            f"{sys.platform}|{sys.version}|{os.uname().release if hasattr(os, 'uname') else 'unknown'}".encode("utf-8")
        ).hexdigest(),
        "method": "host_wall_process",
        "resource_accounting_method": "wait4_rusage",
        "resource_accounting_scope": "worker_process",
        "sandbox": sandbox,
        "sandbox_verified": measurement_verified,
        "role": role,
        "source_sha256": source_digest,
        "input_sha256": input_digest,
        "requested_samples": requested_samples,
        "warmup": warmup_count,
        "sample_ns": measured_ns,
        "resource_usage_samples": resource_usage_samples,
        "output_sha256": output_digest,
        "returncode": final_returncode,
        "timed_out": timed_out,
        "failure": failure,
    }
    record_digest = _measurement_record_digest(record)
    if not measurement_verified:
        samples_seconds: list[float] = []
    else:
        samples_seconds = [value / 1_000_000_000 for value in measured_ns]
    result = WorkerResult(
        returncode=final_returncode,
        stdout="",
        stderr=stderr,
        samples=samples_seconds,
        warmup=warmup_count,
        peak_tracemalloc=None,
        ru_maxrss=(
            int(resource_usage_samples[-1]["peak_rss_bytes"]) // 1024
            if resource_usage_samples else None
        ),
        shape=shape,
        dtype=dtype,
        nbytes=nbytes,
        output_path=None,
        timed_out=timed_out,
        consistent=consistent,
        resource_limits=_parse_limits(workdir / "limits.txt"),
        sandbox=sandbox if measurement_verified else "unconfirmed",
        output_bytes=output_bytes,
        measurement_id=measurement_id,
        measurement_method="host_wall_process",
        measurement_verified=measurement_verified,
        measurement_record_sha256=record_digest,
        measurement_record=record,
        measurement_status="MEASUREMENT_VERIFIED" if measurement_verified else "MEASUREMENT_FAILED",
        resource_usage_samples=resource_usage_samples,
    )
    if result.measurement_verified and not validate_worker_measurement(result):
        result.measurement_verified = False
        result.measurement_status = "MEASUREMENT_FAILED"
        result.samples = []
        result.sandbox = "unconfirmed"
    return result


def _load_worker_output(path: Path):
    import io
    import numpy as np

    limit = 32 * 1024 * 1024
    with path.open("rb") as handle:
        output_bytes = handle.read(limit + 1)
    if len(output_bytes) > limit:
        raise ValueError("worker output exceeds the byte limit")
    if not output_bytes:
        raise ValueError("worker output is empty")
    stream = io.BytesIO(output_bytes)
    output = np.load(stream, allow_pickle=False)
    if stream.tell() != len(output_bytes):
        raise ValueError("worker output has trailing data")
    if output.dtype.hasobject or output.nbytes > limit or output.ndim > 4:
        raise ValueError("worker output has an invalid type or shape")
    if not (np.issubdtype(output.dtype, np.number) or np.issubdtype(output.dtype, np.bool_)):
        raise ValueError("worker output dtype is not numeric")
    return output_bytes, np.array(output, copy=True, order="C")


def _parse_limits(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    parsed: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        parsed[key] = value
    return parsed
