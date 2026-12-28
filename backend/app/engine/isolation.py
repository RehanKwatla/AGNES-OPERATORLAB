"""Bounded runtime capability checks for the local execution provider."""
from dataclasses import asdict, dataclass
import hashlib
import json
import os
import platform
import subprocess
import threading
import time
from pathlib import Path
from typing import Literal, Mapping, Sequence

from app.core.errors import AppError

PROBE_TIMEOUT_SECONDS = 3.0
PROBE_CACHE_SECONDS = 30.0


class SandboxUnavailable(AppError):
    def __init__(self, reason: str, returncode: int | None = None):
        super().__init__(503, "sandbox_unavailable", "OS-isolated execution is unavailable.", {
            "reason": reason, "probe_returncode": returncode,
        })


@dataclass(frozen=True)
class IsolationVerification:
    status: Literal["verified", "unavailable", "unverified"]
    reason: str
    returncode: int | None = None

    def as_dict(self) -> dict:
        return asdict(self)


_cache_lock = threading.Lock()
_cache: dict[str, tuple[float, IsolationVerification]] = {}


def clear_probe_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _process_context() -> tuple[object, ...]:
    """Include host privilege and kernel state that changes namespace capability."""
    status_values: dict[str, str] = {}
    try:
        with open("/proc/self/status", encoding="ascii") as status:
            for line in status:
                key, _, value = line.partition(":")
                if key in {"CapEff", "CapBnd", "NoNewPrivs", "Seccomp"}:
                    status_values[key] = value.strip()
    except OSError:
        pass
    try:
        with open("/proc/self/limits", encoding="ascii") as limits:
            process_limits = limits.read()
    except OSError:
        process_limits = "unavailable"
    return (
        platform.system(), platform.release(), platform.machine(),
        getattr(os, "geteuid", lambda: None)(), getattr(os, "getegid", lambda: None)(),
        tuple(sorted(getattr(os, "getgroups", lambda: [])())),
        tuple(sorted(status_values.items())),
        process_limits,
    )


def _binary_identity(binary: str) -> tuple[int, ...] | None:
    try:
        stat = os.stat(binary)
        return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns,
                stat.st_mode, stat.st_uid, stat.st_gid)
    except OSError:
        return None


def _binary_digest(binary: str) -> str | None:
    digest = hashlib.sha256()
    try:
        with open(binary, "rb") as executable:
            for chunk in iter(lambda: executable.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()


def _fingerprint(
    binary: str,
    execution_argv: Sequence[str],
    probe_argv: Sequence[str],
    env: Mapping[str, str],
    context: Sequence[object],
) -> str:
    payload = {
        "binary": os.path.realpath(binary),
        "binary_identity": _binary_identity(binary),
        "binary_sha256": _binary_digest(binary),
        "execution_argv": list(execution_argv),
        "probe_argv": list(probe_argv),
        "env": sorted((str(key), str(value)) for key, value in env.items()),
        "process_context": _process_context(),
        "sandbox_context": list(context),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def probe_restricted_worker(
    binary: str | None,
    *,
    execution_argv: Sequence[str],
    probe_argv: Sequence[str],
    env: Mapping[str, str],
    context: Sequence[object],
    preexec_fn,
    pass_fds: Sequence[int] = (),
) -> IsolationVerification:
    """Probe the exact non-namespace worker profile used for candidate exec.

    The executable, argv prefix, environment, process privilege state,
    Landlock/seccomp profile identity, workload and resource limits are all in
    the cache fingerprint. Probe and execution differ only in the final Python
    payload argument and use the same pre-exec security setup.
    """
    if binary is None or _binary_identity(binary) is None:
        return IsolationVerification("unavailable", "executable_missing")
    execution_argv = tuple(str(item) for item in execution_argv)
    probe_argv = tuple(str(item) for item in probe_argv)
    env = {str(key): str(value) for key, value in env.items()}
    context = tuple(context)
    if execution_argv[:-1] != probe_argv[:-1]:
        return IsolationVerification("unavailable", "probe_configuration_mismatch")
    if not execution_argv or not probe_argv:
        return IsolationVerification("unavailable", "effective_configuration_missing")
    fingerprint = _fingerprint(binary, execution_argv, probe_argv, env, context)
    now = time.monotonic()
    with _cache_lock:
        cached = _cache.get(fingerprint)
        if cached and now - cached[0] < PROBE_CACHE_SECONDS:
            return cached[1]
    try:
        result = subprocess.run(
            list(probe_argv),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            cwd=context[0] if context and isinstance(context[0], str) else None,
            env=env,
            timeout=PROBE_TIMEOUT_SECONDS,
            check=False,
            close_fds=True,
            pass_fds=tuple(pass_fds),
            preexec_fn=preexec_fn,
        )
        reason = "restricted_worker_profile_passed" if result.returncode == 0 else "restricted_worker_profile_failed"
        verdict = IsolationVerification("verified" if result.returncode == 0 else "unavailable", reason, result.returncode)
    except subprocess.TimeoutExpired:
        verdict = IsolationVerification("unavailable", "probe_timeout")
    except PermissionError:
        verdict = IsolationVerification("unavailable", "permission_denied")
    except FileNotFoundError:
        verdict = IsolationVerification("unavailable", "executable_missing")
    except subprocess.SubprocessError:
        setup_detail = ""
        if context and isinstance(context[0], str):
            try:
                setup_detail = (Path(context[0]) / "limits.txt").read_text(encoding="ascii", errors="replace")[-240:]
            except OSError:
                pass
        reason = "worker_setup_failed" if not setup_detail else "worker_setup_failed:" + setup_detail.strip().replace("\n", ";")
        verdict = IsolationVerification("unavailable", reason)
    except OSError:
        verdict = IsolationVerification("unavailable", "probe_error")
    if _fingerprint(binary, execution_argv, probe_argv, env, context) != fingerprint:
        return IsolationVerification("unavailable", "configuration_changed_during_probe")
    with _cache_lock:
        if len(_cache) >= 8:
            _cache.clear()
        _cache[fingerprint] = (time.monotonic(), verdict)
    return verdict
