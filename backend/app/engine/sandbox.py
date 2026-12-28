import json
import logging
import os
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
from functools import lru_cache
from dataclasses import dataclass
from pathlib import Path

from app.engine.isolation import IsolationVerification, SandboxUnavailable, probe_bubblewrap

logger = logging.getLogger("operatorlab.sandbox")

# The worker is a separate interpreter. It does not import the FastAPI application,
# so database URLs and Agnes keys loaded by the parent are not on its module path.
HARNESS = textwrap.dedent(
    '''
    import builtins
    import importlib.util
    import io
    import json
    import os
    import resource
    import socket
    import sys
    import time
    import tracemalloc
    from pathlib import Path

    import numpy as np
    from scipy import sparse

    def lock_worker():
        # Linux has no seatbelt profile here. Block secret files and new
        # connections inside this interpreter before candidate code is loaded.
        # macOS uses sandbox-exec around the process instead.
        if sys.platform != "linux":
            return
        real_open = io.open
        real_os_open = os.open

        def secret_file(path):
            try:
                name = os.path.basename(os.fspath(path))
            except TypeError:
                return False
            return name == ".env" or name.startswith(".env.")

        def guarded_open(file, *args, **kwargs):
            if secret_file(file):
                raise PermissionError(13, "Permission denied", os.fspath(file))
            return real_open(file, *args, **kwargs)

        def guarded_os_open(path, flags, *args, **kwargs):
            if secret_file(path):
                raise PermissionError(13, "Permission denied", os.fspath(path))
            return real_os_open(path, flags, *args, **kwargs)

        def blocked_network(self, *args, **kwargs):
            raise PermissionError(1, "Operation not permitted")

        io.open = guarded_open
        builtins.open = guarded_open
        os.open = guarded_os_open
        socket.socket.connect = blocked_network
        socket.socket.connect_ex = blocked_network

    def to_dense(value):
        if hasattr(value, "toarray"):
            value = value.toarray()
        return np.ascontiguousarray(np.asarray(value))

    def load_function(path, name):
        spec = importlib.util.spec_from_file_location("operatorlab_candidate", path)
        if spec is None or spec.loader is None:
            raise RuntimeError("Candidate module could not be loaded.")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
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
        lock_worker()
        clock = time.perf_counter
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
        again = to_dense(function(left, right))
        consistent = bool(output.shape == again.shape and output.dtype == again.dtype and np.array_equal(output, again, equal_nan=True))
        for _ in range(int(job["warmup"])):
            function(left, right)
        tracemalloc.start()
        samples = []
        try:
            tracemalloc.reset_peak()
            for _ in range(int(job["samples"])):
                started = clock()
                function(left, right)
                samples.append(clock() - started)
            _current, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        np.save(job["output_path"], output)
        Path(job["metrics_path"]).write_text(json.dumps({
            "samples": samples,
            "warmup": int(job["warmup"]),
            "peak_tracemalloc": int(peak),
            "ru_maxrss": int(rss),
            "shape": list(output.shape),
            "dtype": str(output.dtype),
            "nbytes": int(output.nbytes),
            "consistent": bool(consistent),
        }))

    if __name__ == "__main__":
        try:
            main()
        except Exception as exc:
            Path("worker_error.txt").write_text(type(exc).__name__ + ": " + str(exc))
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
    # Pre-open limits file descriptor before fork so preexec_fn never opens files under lowered RLIMIT_NOFILE.
    limits_path = workdir / "limits.txt"
    fd = os.open(str(limits_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)

    def apply() -> None:
        try:
            lines = [
                f"RLIMIT_AS={_cap_limit(resource.RLIMIT_AS, memory_bytes)}",
                f"RLIMIT_CPU={_cap_limit(resource.RLIMIT_CPU, cpu_seconds)}",
                f"RLIMIT_FSIZE={_cap_limit(resource.RLIMIT_FSIZE, file_bytes)}",
                f"RLIMIT_NOFILE={_cap_limit(resource.RLIMIT_NOFILE, nofile)}",
            ]
            data = ("\n".join(lines) + "\n").encode("ascii", errors="replace")
            os.write(fd, data)
        finally:
            os.close(fd)

    return apply, fd


def _child_env(workdir: Path) -> dict[str, str]:
    inside_bwrap = sys.platform.startswith("linux") and _bwrap_path() is not None and _isolation_policy() != "disabled"
    home_dir = "/workspace" if inside_bwrap else str(workdir)
    tmp_dir = "/tmp" if inside_bwrap else str(workdir)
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
        "HOME": home_dir,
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


def _bwrap_path() -> str | None:
    return shutil.which("bwrap")


@lru_cache(maxsize=4)
def _bwrap_version(bwrap_bin: str) -> str | None:
    try:
        out = subprocess.check_output([bwrap_bin, "--version"], text=True, timeout=3.0, stderr=subprocess.DEVNULL,
                                      env={"PATH": "/usr/bin:/bin", "LANG": "C"})
        return out.strip()
    except Exception:
        return None


def local_verification() -> IsolationVerification:
    if not sys.platform.startswith("linux"):
        return IsolationVerification("unavailable", "unsupported_platform")
    probe_root = Path(tempfile.gettempdir()) / f"agnes-bwrap-probe-{os.geteuid()}"
    probe_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return _verify_bwrap_configuration(
        probe_root,
        probe_root / "harness.py",
        workload_fingerprint=_workload_fingerprint(probe_root),
    )


def sandbox_capabilities() -> dict[str, object]:
    """Report local runtime evidence without asserting remote worker readiness."""
    policy = _isolation_policy()
    role = service_role()
    bwrap_bin = _bwrap_path() if role != "api" and sys.platform.startswith("linux") else None
    verification = IsolationVerification("unverified", "delegated_to_worker") if role == "api" else local_verification()
    available = policy != "disabled" and role != "api" and verification.status == "verified"
    cgroup_v2 = Path("/sys/fs/cgroup/cgroup.controllers").exists() if sys.platform.startswith("linux") else False
    return {
        "platform": sys.platform, "policy": policy, "role": role,
        "backend": "bubblewrap-unshare-net+pid+rlimit" if available else "os-isolation-unavailable",
        "bwrap_available": bwrap_bin is not None,
        "bwrap_runtime_available": verification.status == "verified",
        "verification": verification.as_dict(),
        "execution_available": None if role == "api" else available,
        "bwrap_version": _bwrap_version(bwrap_bin) if bwrap_bin else None,
        "cgroup_v2_available": cgroup_v2,
        "cgroup_v2_writable": cgroup_v2 and os.access("/sys/fs/cgroup", os.W_OK),
        "seccomp_bwrap_flag": bool(bwrap_bin and _bwrap_has_seccomp(bwrap_bin)),
    }


@lru_cache(maxsize=4)
def _bwrap_has_seccomp(bwrap_bin: str) -> bool:
    try:
        out = subprocess.check_output([bwrap_bin, "--help"], text=True, timeout=3.0, stderr=subprocess.STDOUT,
                                      env={"PATH": "/usr/bin:/bin", "LANG": "C"})
        return "--seccomp" in out
    except Exception:
        return False


def require_sandbox() -> str:
    policy = _isolation_policy()
    if service_role() == "api":
        raise SandboxUnavailable("execution_delegated_to_worker")
    if policy == "disabled":
        raise SandboxUnavailable("isolation_disabled")
    verification = local_verification()
    if verification.status != "verified":
        raise SandboxUnavailable(verification.reason, verification.returncode)
    return "bubblewrap-unshare-net+pid+rlimit"


def verify_sandbox_startup(*, role: str | None = None) -> dict[str, object]:
    policy = _isolation_policy()
    role = role or service_role()
    if role == "api":
        from app.config import get_settings
        if not get_settings().rq_async:
            raise RuntimeError("API-only sandbox role requires RQ_ASYNC=true.")
        return sandbox_capabilities()
    caps = sandbox_capabilities()
    if policy == "required" or role == "worker":
        try:
            require_sandbox()
        except SandboxUnavailable as exc:
            raise RuntimeError(f"SANDBOX_OS_ISOLATION={policy}: {exc.details['reason']}") from exc
    logger.info("sandbox_startup policy=%s role=%s status=%s", policy, role, caps["verification"]["status"])
    return caps


def _read_capped(path: Path, limit: int = 16384) -> str:
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        return handle.read(limit + 1)


def sandbox_backend() -> str:
    if _isolation_policy() == "disabled" or service_role() == "api":
        return "os-isolation-unavailable"
    return "bubblewrap-unshare-net+pid+rlimit" if local_verification().status == "verified" else "os-isolation-unavailable"


def _build_bwrap_commands(
    workdir: Path,
    harness_path: Path,
    bwrap_bin: str,
    child_env: dict[str, str],
) -> tuple[list[str], list[str]]:
    cmd: list[str] = [
        bwrap_bin,
        "--unshare-net",
        "--unshare-pid",
        "--unshare-ipc",
        "--unshare-uts",
        "--die-with-parent",
        "--new-session",
        "--clearenv",
        "--proc", "/proc",
        "--dev", "/dev",
        "--tmpfs", "/tmp",
    ]
    # Minimal read-only system runtime allowlist (never bind-mount '/').
    if Path("/usr").exists():
        cmd.extend(["--ro-bind", "/usr", "/usr"])
    for link_name in ("lib", "lib64", "bin", "sbin"):
        p = Path("/") / link_name
        if p.is_symlink():
            target = os.readlink(p)
            cmd.extend(["--symlink", target, f"/{link_name}"])
        elif p.is_dir():
            cmd.extend(["--ro-bind", str(p), str(p)])
    # Mount only ld.so.cache if present (never expose full /etc).
    ld_cache = Path("/etc/ld.so.cache")
    if ld_cache.exists():
        cmd.extend(["--ro-bind", str(ld_cache), str(ld_cache)])
    # Mount virtualenv read-only if distinct from /usr.
    prefix = Path(sys.prefix).resolve()
    base_prefix = Path(sys.base_prefix).resolve()
    if prefix != base_prefix and prefix.exists():
        cmd.extend(["--ro-bind", str(prefix), str(prefix)])
    # Bind ONLY the isolated job workspace as writable /workspace.
    resolved_workdir = workdir.resolve()
    cmd.extend(["--bind", str(resolved_workdir), "/workspace", "--chdir", "/workspace"])
    # Re-inject strictly minimal non-secret environment variables after --clearenv.
    for key, val in child_env.items():
        cmd.extend(["--setenv", key, val])
    # Probe and execution share every namespace, mount, cwd and environment
    # argument. Only the final Python payload changes: harmless `pass` for the
    # probe, runpy of the harness for candidate execution.
    probe_cmd = [*cmd, sys.executable, "-I", "-c", "pass"]
    runpy_payload = f"import runpy; runpy.run_path('/workspace/{harness_path.name}', run_name='__main__')"
    execution_cmd = [*cmd, sys.executable, "-I", "-c", runpy_payload]
    return execution_cmd, probe_cmd


def _build_bwrap_command(workdir: Path, harness_path: Path, bwrap_bin: str) -> list[str]:
    execution_cmd, _ = _build_bwrap_commands(workdir, harness_path, bwrap_bin, _child_env(workdir))
    return execution_cmd


def _verify_bwrap_configuration(
    workdir: Path,
    harness_path: Path,
    *,
    workload_fingerprint: str,
    execution_context: tuple[object, ...] = (),
    binary: str | None = None,
    child_env: dict[str, str] | None = None,
) -> IsolationVerification:
    binary = binary if binary is not None else _bwrap_path()
    if binary is None:
        return IsolationVerification("unavailable", "executable_missing")
    child_env = child_env if child_env is not None else _child_env(workdir)
    execution_cmd, probe_cmd = _build_bwrap_commands(workdir, harness_path, binary, child_env)
    context = (_isolation_policy(), service_role(), workload_fingerprint, *execution_context)
    verification = probe_bubblewrap(
        binary,
        execution_argv=execution_cmd,
        probe_argv=probe_cmd,
        env=child_env,
        context=context,
    )
    if _workload_fingerprint(workdir) != workload_fingerprint:
        return IsolationVerification("unavailable", "workload_changed_during_probe")
    return verification


def _workload_fingerprint(workdir: Path) -> str:
    """Bind cached evidence to the actual files mounted for this execution."""
    import hashlib

    digest = hashlib.sha256()
    for path in sorted(workdir.iterdir(), key=lambda item: item.name):
        if path.name in {"limits.txt", "stdout.txt", "stderr.txt", "worker_error.txt"}:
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
    # Preserve the startup/capability gate, then verify the exact per-job config
    # below. A generic positive probe alone is never sufficient for execution.
    require_sandbox()
    policy = _isolation_policy()
    if service_role() == "api":
        raise SandboxUnavailable("execution_delegated_to_worker")
    if policy == "disabled":
        raise SandboxUnavailable("isolation_disabled")
    binary = _bwrap_path()
    if binary is None:
        raise SandboxUnavailable("executable_missing")
    child_env = _child_env(workdir)
    command, _ = _build_bwrap_commands(workdir, harness_path, binary, child_env)
    workload_fingerprint = _workload_fingerprint(workdir)
    verification = _verify_bwrap_configuration(
        workdir,
        harness_path,
        workload_fingerprint=workload_fingerprint,
        execution_context=execution_context,
        binary=binary,
        child_env=child_env,
    )
    if verification.status != "verified":
        raise SandboxUnavailable(verification.reason, verification.returncode)
    return command, "bubblewrap-unshare-net+pid+rlimit", child_env, workload_fingerprint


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
    output_path = workdir / f"{role}_output.npy"
    metrics_path = workdir / f"{role}_metrics.json"
    job = {
        "role": role,
        "matrix_format": matrix_format,
        "entry_point": entry_point,
        "source_path": None if source_path is None else source_path.name,
        "input_path": input_path.name,
        "output_path": output_path.name,
        "metrics_path": metrics_path.name,
        "warmup": warmup,
        "samples": samples if role != "reference" else 1,
    }
    if role == "reference":
        job["warmup"] = 0
        job["samples"] = 1
    (workdir / "job.json").write_text(json.dumps(job))
    stdout_path = workdir / "stdout.txt"
    stderr_path = workdir / "stderr.txt"
    preexec, limits_fd = _limits(memory_bytes, max(1, int(timeout_seconds) + 1), 32 * 1024 * 1024, workdir)
    resource_context = (memory_bytes, max(1, int(timeout_seconds) + 1), 32 * 1024 * 1024, 256)
    try:
        command, sandbox, child_env, workload_fingerprint = _command(
            workdir,
            harness_path,
            execution_context=resource_context,
        )
        popen_kwargs = {
            "cwd": str(workdir),
            "env": child_env,
            "text": True,
            "start_new_session": True,
            "preexec_fn": preexec,
            "pass_fds": (limits_fd,),
        }
        with stdout_path.open("w", encoding="utf-8", errors="replace") as stdout_handle, stderr_path.open(
            "w", encoding="utf-8", errors="replace"
        ) as stderr_handle:
            if _workload_fingerprint(workdir) != workload_fingerprint:
                raise SandboxUnavailable("workload_changed_before_launch")
            popen_kwargs["stdout"] = stdout_handle
            popen_kwargs["stderr"] = stderr_handle
            try:
                process = subprocess.Popen(command, **popen_kwargs)
            except OSError as exc:
                raise SandboxUnavailable("provider_launch_failed") from exc
            timed_out = False
            try:
                process.wait(timeout=timeout_seconds)
            except subprocess.TimeoutExpired:
                timed_out = True
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
    finally:
        os.close(limits_fd)
    stdout = _sanitize(_read_capped(stdout_path), workdir)
    stderr = _sanitize(_read_capped(stderr_path), workdir)
    error_file = workdir / "worker_error.txt"
    if error_file.exists():
        stderr = _sanitize(stderr + "\n" + error_file.read_text(), workdir)
    if process.returncode != 0 and stderr.lstrip().startswith("bwrap:"):
        raise SandboxUnavailable("namespace_launch_failed", process.returncode)
    metrics = None
    if metrics_path.exists() and not timed_out and process.returncode == 0:
        metrics = json.loads(metrics_path.read_text())
    return WorkerResult(
        returncode=process.returncode,
        stdout=stdout,
        stderr=stderr,
        samples=[] if metrics is None else [float(value) for value in metrics["samples"]],
        warmup=0 if metrics is None else int(metrics["warmup"]),
        peak_tracemalloc=None if metrics is None else int(metrics["peak_tracemalloc"]),
        ru_maxrss=None if metrics is None else int(metrics["ru_maxrss"]),
        shape=None if metrics is None else list(metrics["shape"]),
        dtype=None if metrics is None else str(metrics["dtype"]),
        nbytes=None if metrics is None else int(metrics["nbytes"]),
        output_path=output_path if output_path.exists() else None,
        timed_out=timed_out,
        consistent=None if metrics is None else bool(metrics.get("consistent", True)),
        resource_limits=_parse_limits(workdir / "limits.txt"),
        sandbox=sandbox if process.returncode == 0 and not timed_out else "unconfirmed",
    )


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
