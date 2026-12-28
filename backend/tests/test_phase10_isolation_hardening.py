import concurrent.futures
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pytest

from app.engine import sandbox

pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux") or shutil.which("bwrap") is None,
    reason="Phase 10 isolation hardening tests require Linux with bwrap installed.",
)


def _run_job(source: str, *, timeout: float = 10.0, memory_bytes: int = 512 * 1024 * 1024, marker: str = ""):
    with TemporaryDirectory(prefix=f"p10-{marker}-") as tmp:
        root = Path(tmp)
        input_path = root / "input.npz"
        np.savez(input_path, a=np.array([1.0, 2.0, 3.0]), b=np.array([4.0, 5.0, 6.0]))
        return sandbox.run_worker(
            workdir=root,
            role="candidate",
            matrix_format="vector",
            entry_point="dot_product",
            source=source,
            input_path=input_path,
            warmup=0,
            samples=1,
            timeout_seconds=timeout,
            memory_bytes=memory_bytes,
        )


def test_sandbox_capabilities_and_startup_check_pass_on_bwrap_host():
    caps = sandbox.verify_sandbox_startup()
    assert caps["bwrap_available"] is True
    assert caps["backend"] == "bubblewrap-unshare-net+pid+rlimit"
    assert isinstance(caps["bwrap_version"], str) and "bubblewrap" in caps["bwrap_version"]
    assert isinstance(caps["cgroup_v2_available"], bool)


def test_verify_sandbox_startup_fails_closed_when_required_and_bwrap_missing(monkeypatch):
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setattr(sandbox, "_bwrap_path", lambda: None)
    with pytest.raises(RuntimeError, match="SANDBOX_OS_ISOLATION=required"):
        sandbox.verify_sandbox_startup()


def test_concurrent_bwrap_jobs_isolated_and_independent_timeout():
    ok_src = """
import os, pathlib, numpy as np
def dot_product(a, b):
    # Candidate workspaces are read-only; only isolated /tmp is writable.
    try:
        pathlib.Path("/workspace/job_secret.txt").write_text("job-private")
        raise RuntimeError("WORKSPACE_WRITE_ALLOWED")
    except OSError:
        pass
    return np.dot(a, b)
"""
    hang_src = """
import numpy as np
def dot_product(a, b):
    while True:
        pass
"""
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        f_ok1 = pool.submit(_run_job, ok_src, timeout=10.0, marker="ok1")
        f_ok2 = pool.submit(_run_job, ok_src, timeout=10.0, marker="ok2")
        f_ok3 = pool.submit(_run_job, ok_src, timeout=10.0, marker="ok3")
        f_hang = pool.submit(_run_job, hang_src, timeout=1.5, marker="hang")
        r1, r2, r3, rh = f_ok1.result(), f_ok2.result(), f_ok3.result(), f_hang.result()

    for r in (r1, r2, r3):
        assert r.returncode == 0, r.stderr
        assert r.timed_out is False
        assert r.sandbox == "bubblewrap-unshare-net+pid+rlimit"
        assert r.measurement_verified is True
    assert rh.timed_out is True


def test_worker_crash_cleanup_on_candidate_exception():
    boom_src = """
import numpy as np
def dot_product(a, b):
    raise ZeroDivisionError("intentional crash test")
"""
    res = _run_job(boom_src, marker="exc")
    assert res.returncode != 0
    assert res.timed_out is False
    assert "ZeroDivisionError" in res.stderr


def test_worker_enforces_rlimit_as_on_excessive_allocation():
    oom_src = """
import numpy as np
def dot_product(a, b):
    big = bytearray(2 * 1024 * 1024 * 1024)
    return np.dot(a, b)
"""
    res = _run_job(oom_src, memory_bytes=256 * 1024 * 1024, timeout=10.0, marker="oom")
    assert res.returncode != 0
    assert res.timed_out is False
    assert "MemoryError" in res.stderr or "RLIMIT_AS" in str(res.resource_limits)


def test_installed_but_unusable_bwrap_is_not_reported_ready(monkeypatch, tmp_path):
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setattr(sandbox, "_bwrap_path", lambda: "/usr/bin/bwrap")
    monkeypatch.setattr(sandbox, "local_verification", lambda: sandbox.IsolationVerification("unavailable", "permission_denied"))
    assert sandbox.sandbox_backend() == "os-isolation-unavailable"
    with pytest.raises(RuntimeError, match="SANDBOX_OS_ISOLATION=required"):
        sandbox.verify_sandbox_startup()
    from app.engine.isolation import SandboxUnavailable
    with pytest.raises(SandboxUnavailable, match="OS-isolated execution is unavailable"):
        sandbox._command(tmp_path, tmp_path / "harness.py")
