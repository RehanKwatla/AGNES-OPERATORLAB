"""Bounded runtime capability checks for the local execution provider."""
from dataclasses import asdict, dataclass
import os
import subprocess
import threading
import time
from typing import Literal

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
_cache: dict[str, tuple[float, tuple | None, IsolationVerification]] = {}


def clear_probe_cache() -> None:
    with _cache_lock:
        _cache.clear()


def probe_bubblewrap(binary: str | None) -> IsolationVerification:
    if binary is None:
        return IsolationVerification("unavailable", "executable_missing")
    try:
        stat = os.stat(binary)
        identity = (stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_mode)
    except FileNotFoundError:
        return IsolationVerification("unavailable", "executable_missing")
    except OSError:
        return IsolationVerification("unavailable", "executable_inaccessible")
    now = time.monotonic()
    with _cache_lock:
        cached = _cache.get(binary)
        if cached and cached[1] == identity and now - cached[0] < PROBE_CACHE_SECONDS:
            return cached[2]
    try:
        result = subprocess.run(
            [binary, "--unshare-net", "--unshare-pid", "--unshare-ipc", "--unshare-uts",
             "--die-with-parent", "--new-session", "--clearenv", "--ro-bind", "/", "/",
             "--proc", "/proc", "--dev", "/dev", "/bin/true"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            env={"PATH": "/usr/bin:/bin", "LANG": "C"},
            timeout=PROBE_TIMEOUT_SECONDS, check=False, close_fds=True,
        )
        error = (result.stderr or b"").lower()
        denied = b"permission denied" in error or b"operation not permitted" in error
        reason = "namespace_probe_passed" if result.returncode == 0 else (
            "permission_denied" if denied else "namespace_probe_failed"
        )
        verdict = IsolationVerification("verified" if result.returncode == 0 else "unavailable", reason, result.returncode)
    except subprocess.TimeoutExpired:
        verdict = IsolationVerification("unavailable", "probe_timeout")
    except PermissionError:
        verdict = IsolationVerification("unavailable", "permission_denied")
    except FileNotFoundError:
        verdict = IsolationVerification("unavailable", "executable_missing")
    except OSError:
        verdict = IsolationVerification("unavailable", "probe_error")
    with _cache_lock:
        if len(_cache) >= 8:
            _cache.clear()
        _cache[binary] = (time.monotonic(), identity, verdict)
    return verdict
