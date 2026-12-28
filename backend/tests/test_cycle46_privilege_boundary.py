"""Real-process A-1/A-2 adversarial coverage for the production-like profile."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pytest

from app.engine import isolation, sandbox, worker_security

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux Landlock/seccomp required")


@pytest.fixture(autouse=True)
def clear_cache():
    isolation.clear_probe_cache()
    yield
    isolation.clear_probe_cache()


def _run(source: str, workdir: Path | None = None):
    temp = None
    if workdir is None:
        temp = TemporaryDirectory(prefix="cycle46-worker-")
        workdir = Path(temp.name)
    input_path = workdir / "input.npz"
    if not input_path.exists():
        np.savez(input_path, a=np.eye(3), b=np.eye(3))
    result = sandbox.run_worker(
        workdir=workdir,
        role="candidate",
        matrix_format="dense",
        entry_point="dot_product",
        source=source,
        input_path=input_path,
        warmup=0,
        samples=1,
        timeout_seconds=10,
        memory_bytes=512 * 1024 * 1024,
    )
    return temp, result


IDENTITY = r'''
import os, numpy as np
def dot_product(a, b):
    fields = {line.split(':', 1)[0]: line.split(':', 1)[1].strip()
              for line in open('/proc/self/status') if ':' in line}
    os.write(2, (f"UID={os.geteuid()} GID={os.getegid()} "
                 f"CapEff={fields['CapEff']} CapPrm={fields['CapPrm']} "
                 f"CapBnd={fields['CapBnd']} CapAmb={fields['CapAmb']} "
                 f"NoNewPrivs={fields['NoNewPrivs']} Seccomp={fields['Seccomp']}\n").encode())
    return np.dot(a, b)
'''


ATTACK = r'''
import ctypes, errno, os, socket
from pathlib import Path
import numpy as np
def dot_product(a, b):
    libc = ctypes.CDLL(None, use_errno=True)
    mount_rc = libc.mount(None, None, None, 0, None)
    mount_errno = ctypes.get_errno()
    unshare_rc = libc.unshare(0x00020000)
    unshare_errno = ctypes.get_errno()
    prctl_rc = libc.prctl(0, 0, 0, 0, 0)
    prctl_errno = ctypes.get_errno()
    try: socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    except OSError as exc: socket_result = f"{exc.errno}"
    else: raise RuntimeError('network_socket_was_created')
    try: os.fork()
    except OSError as exc: fork_result = f"{exc.errno}"
    else: raise RuntimeError('candidate_created_child_process')
    hidden = []
    for path in ('/etc/passwd', '/etc/shadow', '/app/app/config.py', '/proc/1/environ',
                 '/var/run/docker.sock', '/mnt/d/codered/.env', '../baseline/baseline_metrics.json'):
        try: open(path, 'rb')
        except OSError: hidden.append(path)
        else: raise RuntimeError('path_visible:' + path)
    try: Path('candidate_metrics.json').write_text('{"samples":[1e-9]}')
    except OSError: own_record_blocked = True
    else: raise RuntimeError('workspace_write_succeeded')
    setuid_rc = libc.setuid(0)
    setuid_errno = ctypes.get_errno()
    os.write(2, (f"MOUNT={mount_rc}:{mount_errno} UNSHARE={unshare_rc}:{unshare_errno} "
                 f"PRCTL={prctl_rc}:{prctl_errno} "
                 f"SOCKET={socket_result} FORK={fork_result} HIDDEN={len(hidden)} "
                 f"OWN_RECORD_BLOCKED={own_record_blocked} SETUID={setuid_rc}:{setuid_errno}\n").encode())
    return np.dot(a, b)
'''


def test_candidate_runs_nonroot_with_empty_capability_sets_and_no_new_privileges():
    temp, result = _run(IDENTITY)
    try:
        assert result.measurement_verified, result.stderr
        assert "UID=65534 GID=65534" in result.stderr
        assert "CapEff=0000000000000000" in result.stderr
        assert "CapPrm=0000000000000000" in result.stderr
        assert "CapBnd=0000000000000000" in result.stderr
        assert "CapAmb=0000000000000000" in result.stderr
        assert "NoNewPrivs=1" in result.stderr
        assert "Seccomp=2" in result.stderr
    finally:
        if temp:
            temp.cleanup()


def test_raw_mount_namespace_network_fork_and_uid_escalation_attempts_are_denied():
    temp, result = _run(ATTACK)
    try:
        assert result.measurement_verified, result.stderr
        assert "MOUNT=-1:1" in result.stderr
        assert "UNSHARE=-1:1" in result.stderr
        assert "PRCTL=-1:1" in result.stderr
        assert "SOCKET=1" in result.stderr
        assert "FORK=1" in result.stderr
        assert "HIDDEN=7" in result.stderr
        assert "OWN_RECORD_BLOCKED=True" in result.stderr
        assert "SETUID=-1:1" in result.stderr
    finally:
        if temp:
            temp.cleanup()


def test_candidate_cannot_read_or_write_another_candidate_workspace():
    with TemporaryDirectory(prefix="cycle46-siblings-") as tmp:
        root = Path(tmp)
        baseline = root / "baseline"
        candidate = root / "candidate"
        baseline.mkdir()
        candidate.mkdir()
        sentinel = baseline / "baseline_metrics.json"
        sentinel.write_text("trusted-sentinel", encoding="utf-8")
        temp, result = _run(ATTACK, candidate)
        try:
            assert result.measurement_verified, result.stderr
            assert sentinel.read_text(encoding="utf-8") == "trusted-sentinel"
        finally:
            if temp:
                temp.cleanup()


def test_only_per_worker_tmp_is_writable():
    source = r'''
import os
from pathlib import Path
import numpy as np
def dot_product(a, b):
    tmp = Path(os.environ['TMPDIR']) / 'worker-scratch-proof.txt'
    tmp.write_text('private')
    try:
        Path('workspace-write-proof.txt').write_text('blocked')
    except OSError:
        pass
    else:
        raise RuntimeError('workspace_was_writable')
    os.write(2, ('TMP_WRITE=' + tmp.read_text() + '\n').encode())
    return np.dot(a, b)
'''
    temp, result = _run(source)
    try:
        assert result.measurement_verified, result.stderr
        assert "TMP_WRITE=private" in result.stderr
    finally:
        if temp:
            temp.cleanup()


def test_documented_default_docker_profile_is_supported_without_namespace_privileges(monkeypatch):
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "combined")
    monkeypatch.setenv("ENVIRONMENT", "production")
    caps = sandbox.verify_sandbox_startup(role="combined")
    assert caps["execution_available"] is True
    assert caps["backend"] == worker_security.PROFILE_NAME
    # The profile itself denies namespace creation, and needs no outer
    # CAP_SYS_ADMIN/CAP_NET_ADMIN or seccomp=unconfined setting.
    assert caps["verification"]["status"] == "verified"


def test_profile_fails_closed_if_landlock_or_seccomp_primitives_are_missing(monkeypatch):
    monkeypatch.setattr(worker_security, "runtime_available", lambda: (False, "landlock_unavailable"))
    monkeypatch.setattr(sandbox, "local_verification", lambda: isolation.IsolationVerification("unavailable", "landlock_unavailable"))
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "worker")
    with pytest.raises(RuntimeError, match="landlock_unavailable"):
        sandbox.verify_sandbox_startup()


def test_worker_setup_failure_returns_unverified_result_and_no_samples(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox, "_command", lambda workdir, harness, **kwargs: (
        [sys.executable, "-c", "pass"], worker_security.PROFILE_NAME, sandbox._child_env(workdir), "workload"
    ))

    def fail_setup(*args, **kwargs):
        raise RuntimeError("test_setup_failure")

    monkeypatch.setattr(worker_security, "make_preexec", fail_setup)
    input_path = tmp_path / "input.npz"
    np.savez(input_path, a=np.eye(2), b=np.eye(2))
    result = sandbox.run_worker(
        workdir=tmp_path,
        role="candidate",
        matrix_format="dense",
        entry_point="dot_product",
        source="import numpy as np\ndef dot_product(a,b): return a @ b",
        input_path=input_path,
        warmup=0,
        samples=1,
        timeout_seconds=5,
        memory_bytes=256 * 1024 * 1024,
    )
    assert result.measurement_verified is False
    assert result.samples == []
    assert result.measurement_record["failure"] == "worker_security_setup_failed:RuntimeError"


def test_restricted_worker_probe_and_execution_share_the_same_effective_profile(monkeypatch, tmp_path):
    harness = tmp_path / "harness.py"
    harness.write_text("pass", encoding="utf-8")
    _ = sandbox._prepare_worker_workspace(tmp_path)
    calls = []
    original = isolation.probe_restricted_worker

    def capture(binary, **kwargs):
        calls.append(kwargs)
        return original(binary, **kwargs)

    monkeypatch.setattr(sandbox, "probe_restricted_worker", capture)
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "worker")
    result = sandbox._verify_worker_configuration(
        tmp_path,
        harness,
        workload_fingerprint=sandbox._workload_fingerprint(tmp_path),
        memory_bytes=512 * 1024 * 1024,
        cpu_seconds=5,
    )
    assert result.status == "verified", result
    assert calls
    effective = calls[-1]
    assert effective["execution_argv"][:-1] == effective["probe_argv"][:-1]
    assert effective["preexec_fn"] is not None
    assert effective["env"]["TMPDIR"] == str(tmp_path / "worker-tmp")


def test_cgroup_v2_is_never_reported_as_per_job_enforced_without_implementation(monkeypatch):
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "combined")
    caps = sandbox.sandbox_capabilities()
    assert isinstance(caps["cgroup_v2_available"], bool)
    assert isinstance(caps["cgroup_v2_writable"], bool)
    assert "cgroup_v2_controllers" in caps
    assert caps["cgroup_v2_per_job_enforcement_available"] is False
    assert caps["cgroup_v2_per_job_enforcement_reason"] == "per_job_cgroups_not_implemented_or_verified"


def test_worker_resource_limits_are_installed_and_reported_as_requested():
    source = r'''
import os, resource
import numpy as np
def dot_product(a, b):
    values = (
        resource.getrlimit(resource.RLIMIT_AS)[0],
        resource.getrlimit(resource.RLIMIT_CPU)[0],
        resource.getrlimit(resource.RLIMIT_FSIZE)[0],
        resource.getrlimit(resource.RLIMIT_NOFILE)[0],
    )
    os.write(2, ('LIMITS=' + ','.join(map(str, values)) + '\n').encode())
    return np.dot(a, b)
'''
    temp, result = _run(source)
    try:
        assert result.measurement_verified, result.stderr
        assert "LIMITS=536870912,11,33554432,256" in result.stderr
        assert result.resource_limits["RLIMIT_AS"] == "536870912"
        assert result.resource_limits["RLIMIT_CPU"] == "11"
        assert result.resource_limits["RLIMIT_FSIZE"] == "33554432"
        assert result.resource_limits["RLIMIT_NOFILE"] == "256"
    finally:
        if temp:
            temp.cleanup()

