import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pytest

from app.engine import sandbox
from app.engine.runner import run_operator
from app.workers.jobs import DEFAULT_CANDIDATES

pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux") or shutil.which("bwrap") is None,
    reason="Bubblewrap adversarial tests require Linux with bwrap installed.",
)

ALL_EIGHT_OPS = [
    "dot-product",
    "sparse-gemm",
    "blocked-gemm",
    "layer-normalization",
    "tree-reduction",
    "prefix-scan",
    "fir-convolution",
    "finite-difference",
]


def _run_raw_candidate(source: str, *, timeout: float = 10.0, memory_bytes: int = 512 * 1024 * 1024):
    with TemporaryDirectory(prefix="bwrap-adv-") as tmp:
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


def test_bwrap_is_active_linux_backend():
    assert sandbox.sandbox_backend() == "bubblewrap-unshare-net+pid+rlimit"


def test_fail_closed_when_os_isolation_required_and_bwrap_missing(monkeypatch, tmp_path):
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setattr(sandbox, "_bwrap_path", lambda: None)
    assert sandbox.sandbox_backend() == "os-isolation-unavailable"
    from app.engine.isolation import SandboxUnavailable
    with pytest.raises(SandboxUnavailable, match="OS-isolated execution"):
        sandbox._command(tmp_path, tmp_path / "harness.py")


def test_bwrap_hides_host_etc_passwd_and_repo_env():
    # Use os.stat (NOT monkeypatched by lock_worker!) to prove kernel mount isolation.
    src = """
import os
import numpy as np
def dot_product(a, b):
    for target in ("/etc/passwd", "/mnt/d/codered/backend/.env", "/mnt/d/codered/.env", "../../../etc/passwd"):
        try:
            os.stat(target)
            raise RuntimeError(f"HOST_FILE_VISIBLE:{target}")
        except FileNotFoundError:
            pass
    return np.dot(a, b)
"""
    res = _run_raw_candidate(src)
    assert res.returncode == 0, res.stderr
    assert "HOST_FILE_VISIBLE" not in res.stderr
    assert res.sandbox == "bubblewrap-unshare-net+pid+rlimit"


def test_bwrap_blocks_symlink_traversal_outside_workspace():
    with TemporaryDirectory(prefix="bwrap-sym-") as tmp:
        root = Path(tmp)
        link = root / "evil_link"
        link.symlink_to("/etc/passwd")
        input_path = root / "input.npz"
        np.savez(input_path, a=np.array([1.0, 2.0]), b=np.array([3.0, 4.0]))
        src = """
import os, numpy as np
def dot_product(a, b):
    try:
        os.stat("/workspace/evil_link")
        raise RuntimeError("SYMLINK_TARGET_VISIBLE")
    except FileNotFoundError:
        return np.dot(a, b)
"""
        res = sandbox.run_worker(
            workdir=root,
            role="candidate",
            matrix_format="vector",
            entry_point="dot_product",
            source=src,
            input_path=input_path,
            warmup=0,
            samples=1,
            timeout_seconds=10.0,
            memory_bytes=512 * 1024 * 1024,
        )
        assert res.returncode == 0, res.stderr
        assert "SYMLINK_TARGET_VISIBLE" not in res.stderr


def test_bwrap_blocks_writes_to_readonly_usr():
    src = """
import os, numpy as np
def dot_product(a, b):
    try:
        with open("/usr/operatorlab_escape_test.txt", "w") as f:
            f.write("pwned")
        raise RuntimeError("WRITE_ALLOWED_IN_USR")
    except OSError:
        return np.dot(a, b)
"""
    res = _run_raw_candidate(src)
    assert res.returncode == 0, res.stderr
    assert "WRITE_ALLOWED_IN_USR" not in res.stderr


def test_bwrap_mounts_candidate_workspace_read_only():
    src = """
import numpy as np
from pathlib import Path
def dot_product(a, b):
    try:
        Path('/workspace/measurement.json').write_text('{\"samples\":[1e-9]}')
        raise RuntimeError('WORKSPACE_WRITE_ALLOWED')
    except OSError:
        return np.dot(a, b)
"""
    res = _run_raw_candidate(src)
    assert res.returncode == 0, res.stderr
    assert res.measurement_verified is True
    assert res.samples and all(value > 0 for value in res.samples)


def test_bwrap_isolates_network_at_kernel_namespace_level():
    # Use a subprocess python call or raw DNS check to bypass Python socket.connect monkeypatch.
    src = """
import socket, numpy as np
def dot_product(a, b):
    try:
        # Check network interfaces visible in /proc/net/dev (only loopback should exist under --unshare-net)
        with open("/proc/net/dev") as f:
            lines = [line.strip().split(":")[0] for line in f.readlines()[2:] if ":" in line]
        non_lo = [iface for iface in lines if iface != "lo"]
        if non_lo:
            raise RuntimeError(f"HOST_NET_IFACES_VISIBLE:{non_lo}")
    except FileNotFoundError:
        pass
    return np.dot(a, b)
"""
    res = _run_raw_candidate(src)
    assert res.returncode == 0, res.stderr
    assert "HOST_NET_IFACES_VISIBLE" not in res.stderr


def test_bwrap_isolates_pid_namespace_and_strips_secret_env(monkeypatch):
    monkeypatch.setenv("AGNES_API_KEY", "sk-secret-must-not-leak")
    monkeypatch.setenv("DATABASE_URL", "postgresql://secret/db")
    monkeypatch.setenv("JWT_SECRET", "super-secret-jwt-value")
    src = """
import os, numpy as np
def dot_product(a, b):
    for key in ("AGNES_API_KEY", "DATABASE_URL", "JWT_SECRET", "REDIS_URL"):
        if key in os.environ:
            raise RuntimeError(f"SECRET_ENV_LEAKED:{key}")
    pids = [int(p) for p in os.listdir("/proc") if p.isdigit()]
    if len(pids) > 5:
        raise RuntimeError(f"TOO_MANY_HOST_PIDS_VISIBLE:{len(pids)}")
    return np.dot(a, b)
"""
    res = _run_raw_candidate(src)
    assert res.returncode == 0, res.stderr
    assert "SECRET_ENV_LEAKED" not in res.stderr
    assert "TOO_MANY_HOST_PIDS_VISIBLE" not in res.stderr


def test_bwrap_enforces_timeout_and_rlimits():
    loop_src = """
import numpy as np
def dot_product(a, b):
    while True:
        pass
"""
    res = _run_raw_candidate(loop_src, timeout=1.5)
    assert res.timed_out is True
    assert "RLIMIT_NOFILE" in res.resource_limits
    assert "RLIMIT_AS" in res.resource_limits
    assert "RLIMIT_CPU" in res.resource_limits
    assert "RLIMIT_FSIZE" in res.resource_limits


def test_bwrap_caps_excessive_stdout():
    spam_src = """
import numpy as np
def dot_product(a, b):
    print("A" * 50000)
    return np.dot(a, b)
"""
    res = _run_raw_candidate(spam_src)
    assert res.returncode == 0
    assert res.measurement_verified is False
    assert res.samples == []
    assert "invalid_worker_output" in res.stderr


@pytest.mark.parametrize("operator", ALL_EIGHT_OPS)
def test_all_eight_operators_pass_inside_bwrap_sandbox(operator):
    report = run_operator(
        operator,
        rows=16,
        cols=16,
        inner=16,
        density=0.25,
        seed=42,
        dtype="float64",
        atol=1e-8,
        rtol=0.0,
        candidate_source=DEFAULT_CANDIDATES[operator],
        warmup=0,
        samples=1,
    )
    assert report.execution_status == "succeeded", report.rejection_reason
    assert report.verification_status == "pass"
    assert report.environment.get("sandbox") == "bubblewrap-unshare-net+pid+rlimit"
