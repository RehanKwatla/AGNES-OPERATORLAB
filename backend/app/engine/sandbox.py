import json
import os
import resource
import signal
import subprocess
import sys
import textwrap
from dataclasses import dataclass
from pathlib import Path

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


def _limits(memory_bytes: int, cpu_seconds: int, file_bytes: int, workdir: Path):
    def apply() -> None:
        lines = [
            f"RLIMIT_AS={_cap_limit(resource.RLIMIT_AS, memory_bytes)}",
            f"RLIMIT_CPU={_cap_limit(resource.RLIMIT_CPU, cpu_seconds)}",
            f"RLIMIT_FSIZE={_cap_limit(resource.RLIMIT_FSIZE, file_bytes)}",
        ]
        (workdir / "limits.txt").write_text("\n".join(lines))

    return apply


def _child_env(workdir: Path) -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "TMPDIR": str(workdir),
        "HOME": str(workdir),
        "MPLCONFIGDIR": str(workdir),
    }
    return env


def _read_capped(path: Path, limit: int = 16384) -> str:
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        return handle.read(limit)


def sandbox_backend() -> str:
    if sys.platform == "darwin" and os.path.exists("/usr/bin/sandbox-exec"):
        return "sandbox-exec-deny-network+rlimit"
    if sys.platform.startswith("linux"):
        return "process-guard+rlimit"
    return "subprocess-rlimit"


def _command(workdir: Path, harness_path: Path) -> tuple[list[str], str]:
    command = [sys.executable, "-I", str(harness_path)]
    if sys.platform.startswith("linux"):
        return command, "process-guard+rlimit"
    if sys.platform != "darwin" or not os.path.exists("/usr/bin/sandbox-exec"):
        return command, "subprocess-rlimit"
    repo = Path(__file__).resolve().parents[3]
    denied = [repo / ".env", repo / "backend" / ".env"]
    deny_rules = "\n".join(f'(deny file-read* (literal "{path}"))' for path in denied)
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
    popen_kwargs = {
        "cwd": str(workdir),
        "env": _child_env(workdir),
        "text": True,
        "start_new_session": True,
        "preexec_fn": _limits(memory_bytes, max(1, int(timeout_seconds) + 1), 32 * 1024 * 1024, workdir),
    }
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
