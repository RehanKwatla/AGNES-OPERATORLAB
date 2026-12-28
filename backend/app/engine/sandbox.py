import json
import logging
import os
import resource
import shutil
import signal
import subprocess
import sys
import textwrap
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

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


def _isolation_policy() -> str:
    raw = os.environ.get("SANDBOX_OS_ISOLATION", "").strip().lower()
    if raw in {"required", "auto", "disabled"}:
        return raw
    try:
        from app.config import get_settings

        val = str(get_settings().sandbox_os_isolation).strip().lower()
        if val in {"required", "auto", "disabled"}:
            return val
    except Exception:
        pass
    return "auto"


def _bwrap_path() -> str | None:
    return shutil.which("bwrap")


def _bwrap_version(bwrap_bin: str) -> str | None:
    try:
        out = subprocess.check_output([bwrap_bin, "--version"], text=True, timeout=5.0, stderr=subprocess.DEVNULL)
        return out.strip()
    except Exception:
        return None


@lru_cache(maxsize=4)
def _bwrap_runtime_available(bwrap_bin: str) -> bool:
    """Probe namespace creation, which executable detection alone cannot establish."""
    try:
        result = subprocess.run(
            [
                bwrap_bin, "--unshare-net", "--unshare-pid", "--unshare-ipc",
                "--unshare-uts", "--die-with-parent", "--new-session",
                "--clearenv", "--ro-bind", "/", "/", "--proc", "/proc",
                "--dev", "/dev", "/bin/true",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def sandbox_capabilities() -> dict[str, object]:
    """Report actual detected OS isolation capabilities without guessing or faking support."""
    bwrap_bin = _bwrap_path() if sys.platform.startswith("linux") else None
    cgroup_v2 = Path("/sys/fs/cgroup/cgroup.controllers").exists() if sys.platform.startswith("linux") else False
    cgroup_writable = os.access("/sys/fs/cgroup", os.W_OK) if cgroup_v2 else False
    return {
        "platform": sys.platform,
        "policy": _isolation_policy(),
        "backend": sandbox_backend(),
        "bwrap_available": bwrap_bin is not None,
        "bwrap_runtime_available": bool(bwrap_bin and _bwrap_runtime_available(bwrap_bin)),
        "bwrap_version": _bwrap_version(bwrap_bin) if bwrap_bin is not None else None,
        "cgroup_v2_available": cgroup_v2,
        "cgroup_v2_writable": cgroup_writable,
        "seccomp_bwrap_flag": bool(bwrap_bin is not None and _bwrap_has_seccomp(bwrap_bin)),
    }


def _bwrap_has_seccomp(bwrap_bin: str) -> bool:
    try:
        out = subprocess.check_output([bwrap_bin, "--help"], text=True, timeout=5.0, stderr=subprocess.STDOUT)
        return "--seccomp" in out
    except Exception:
        return False


def verify_sandbox_startup() -> dict[str, object]:
    """Fail-closed startup check: raises RuntimeError if OS isolation is required but unavailable."""
    caps = sandbox_capabilities()
    if caps["policy"] == "required" and caps["backend"] in {"os-isolation-unavailable", "process-guard+rlimit", "subprocess-rlimit"}:
        logger.error("sandbox_startup_check_failed backend=%s policy=%s", caps["backend"], caps["policy"])
        raise RuntimeError(
            f"SANDBOX_OS_ISOLATION=required, but backend '{caps['backend']}' does not provide OS-level isolation."
        )
    logger.info("sandbox_startup_check_passed backend=%s policy=%s", caps["backend"], caps["policy"])
    return caps


def _read_capped(path: Path, limit: int = 16384) -> str:
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        return handle.read(limit + 1)


def sandbox_backend() -> str:
    policy = _isolation_policy()
    if sys.platform == "darwin" and os.path.exists("/usr/bin/sandbox-exec"):
        if policy == "disabled":
            return "subprocess-rlimit-unisolated"
        return "sandbox-exec-deny-network+rlimit"
    if sys.platform.startswith("linux"):
        bwrap_bin = _bwrap_path()
        if policy != "disabled" and bwrap_bin is not None:
            if _bwrap_runtime_available(bwrap_bin):
                return "bubblewrap-unshare-net+pid+rlimit"
            return "os-isolation-unavailable"
        if policy == "required":
            return "os-isolation-unavailable"
        return "process-guard+rlimit"
    return "subprocess-rlimit"


def _build_bwrap_command(workdir: Path, harness_path: Path, bwrap_bin: str) -> list[str]:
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
    for key, val in _child_env(workdir).items():
        cmd.extend(["--setenv", key, val])
    cmd.extend([sys.executable, "-I", f"/workspace/{harness_path.name}"])
    return cmd


def _command(workdir: Path, harness_path: Path) -> tuple[list[str], str]:
    policy = _isolation_policy()
    command = [sys.executable, "-I", str(harness_path)]
    if sys.platform.startswith("linux"):
        if policy == "disabled":
            logger.warning("sandbox_isolation_disabled policy=disabled platform=linux")
            return command, "process-guard+rlimit"
        bwrap_bin = _bwrap_path()
        if bwrap_bin is not None:
            if not _bwrap_runtime_available(bwrap_bin):
                raise RuntimeError("Bubblewrap is installed but namespace creation is unavailable. OS-isolated execution is blocked.")
            return _build_bwrap_command(workdir, harness_path, bwrap_bin), "bubblewrap-unshare-net+pid+rlimit"
        if policy == "required":
            logger.error("sandbox_isolation_failed reason=bwrap_missing policy=required")
            raise RuntimeError("OS isolation is required (SANDBOX_OS_ISOLATION=required), but bubblewrap (bwrap) is unavailable.")
        logger.warning("sandbox_fallback_process_guard reason=bwrap_missing policy=auto")
        return command, "process-guard+rlimit"
    if sys.platform != "darwin" or not os.path.exists("/usr/bin/sandbox-exec"):
        if policy == "required":
            raise RuntimeError("OS isolation is required, but no supported OS sandbox backend is available on this platform.")
        return command, "subprocess-rlimit"
    if policy == "disabled":
        return command, "subprocess-rlimit-unisolated"
    repo = Path(__file__).resolve().parents[3]
    home = Path.home()
    denied = [
        repo / ".env",
        repo / "backend" / ".env",
        home / ".ssh",
        home / ".aws",
        home / ".gnupg",
        home / ".kube",
        home / ".npmrc",
    ]
    deny_rules = "\n".join(
        f'(deny file-read* (subpath "{path}"))' if path.is_dir() else f'(deny file-read* (literal "{path}"))'
        for path in denied
    )
    profile = workdir / "seatbelt.sb"
    # allow-default keeps the interpreter and NumPy readable. A blanket deny of
    # the home directory also denies the virtualenv, and a later allow does not
    # override that deny on this OS. Network and the known secret files are denied.
    profile.write_text(
        "(version 1)\n"
        "(allow default)\n"
        "(deny network*)\n"
        f"{deny_rules}\n"
    )
    return ["/usr/bin/sandbox-exec", "-f", str(profile), *command], "sandbox-exec-deny-network+rlimit"


def _truncate(text: str, limit: int = 16384) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n…[truncated]"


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
    command, sandbox = _command(workdir, harness_path)
    stdout_path = workdir / "stdout.txt"
    stderr_path = workdir / "stderr.txt"
    preexec, limits_fd = _limits(memory_bytes, max(1, int(timeout_seconds) + 1), 32 * 1024 * 1024, workdir)
    popen_kwargs = {
        "cwd": str(workdir),
        "env": _child_env(workdir),
        "text": True,
        "start_new_session": True,
        "preexec_fn": preexec,
        "pass_fds": (limits_fd,),
    }
    try:
        with stdout_path.open("w", encoding="utf-8", errors="replace") as stdout_handle, stderr_path.open(
            "w", encoding="utf-8", errors="replace"
        ) as stderr_handle:
            popen_kwargs["stdout"] = stdout_handle
            popen_kwargs["stderr"] = stderr_handle
            process = subprocess.Popen(command, **popen_kwargs)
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
        sandbox=sandbox,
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
