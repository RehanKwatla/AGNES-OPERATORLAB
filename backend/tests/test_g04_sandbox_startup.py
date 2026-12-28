import asyncio
from contextlib import asynccontextmanager
import sys
from types import SimpleNamespace
import subprocess

import pytest

from app.engine import isolation, sandbox
from app.engine.isolation import IsolationVerification, SandboxUnavailable


@pytest.fixture(autouse=True)
def reset_probe_cache():
    isolation.clear_probe_cache()
    yield
    isolation.clear_probe_cache()


def probe_config(binary, *, env=None, suffix="candidate"):
    env = env or {"PATH": "/usr/bin:/bin", "LANG": "C"}
    prefix = [str(binary), "--unshare-net", "--unshare-pid", "--ro-bind", "/usr", "/usr"]
    execution = [*prefix, sys.executable, "-I", "-c", suffix]
    probe = [*prefix, sys.executable, "-I", "-c", "pass"]
    return {"execution_argv": execution, "probe_argv": probe, "env": env}


def test_missing_and_inaccessible_executable(tmp_path):
    assert isolation.probe_bubblewrap(None).reason == "executable_missing"
    assert isolation.probe_bubblewrap(str(tmp_path / "missing")).reason == "executable_missing"


@pytest.mark.parametrize("outcome, status, reason, code", [
    (0, "verified", "namespace_probe_passed", 0),
    (1, "unavailable", "permission_denied", 1),
    (7, "unavailable", "namespace_probe_failed", 7),
])
def test_probe_results_and_clean_environment(monkeypatch, tmp_path, outcome, status, reason, code):
    binary = tmp_path / "bwrap"
    binary.touch()
    calls = []
    monkeypatch.setenv("PRIVATE_TEST_SECRET", "must-not-be-forwarded")
    def run(args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(returncode=outcome, stderr=b"Operation not permitted" if outcome == 1 else b"")
    monkeypatch.setattr(isolation.subprocess, "run", run)
    config = probe_config(binary)
    verdict = isolation.probe_bubblewrap(str(binary), **config)
    assert (verdict.status, verdict.reason, verdict.returncode) == (status, reason, code)
    assert isolation.probe_bubblewrap(str(binary), **config) == verdict
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert "--unshare-net" in args and "--unshare-pid" in args
    assert kwargs["timeout"] == isolation.PROBE_TIMEOUT_SECONDS
    assert "PRIVATE_TEST_SECRET" not in kwargs["env"]
    binary.write_bytes(b"changed")
    isolation.probe_bubblewrap(str(binary), **config)
    assert len(calls) == 2


@pytest.mark.parametrize("error, reason", [
    (subprocess.TimeoutExpired("bwrap", 3), "probe_timeout"),
    (PermissionError(), "permission_denied"),
    (FileNotFoundError(), "executable_missing"),
    (OSError(), "probe_error"),
])
def test_probe_exceptions(monkeypatch, tmp_path, error, reason):
    binary = tmp_path / "bwrap"
    binary.touch()
    def fail(*args, **kwargs):
        raise error
    monkeypatch.setattr(isolation.subprocess, "run", fail)
    verdict = isolation.probe_bubblewrap(str(binary), **probe_config(binary))
    assert verdict.status == "unavailable" and verdict.reason == reason
    assert verdict.returncode is None


def test_required_startup_and_auto_execution_fail_closed(monkeypatch, tmp_path):
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "combined")
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setattr(sandbox, "local_verification", lambda: IsolationVerification("unavailable", "permission_denied", 1))
    with pytest.raises(RuntimeError, match="SANDBOX_OS_ISOLATION=required"):
        sandbox.verify_sandbox_startup()
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "auto")
    assert sandbox.verify_sandbox_startup()["execution_available"] is False
    with pytest.raises(SandboxUnavailable) as error:
        sandbox._command(tmp_path, tmp_path / "harness.py")
    assert error.value.code == "sandbox_unavailable"
    assert error.value.details["probe_returncode"] == 1


def test_disabled_production_is_forbidden_and_local_cannot_execute(monkeypatch):
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "disabled")
    monkeypatch.setenv("ENVIRONMENT", "production")
    with pytest.raises(SandboxUnavailable, match="OS-isolated"):
        sandbox.verify_sandbox_startup()
    monkeypatch.setenv("ENVIRONMENT", "local")
    monkeypatch.delenv("RENDER", raising=False)
    with pytest.raises(SandboxUnavailable) as error:
        sandbox.require_sandbox()
    assert error.value.details["reason"] == "isolation_disabled"


def test_api_role_requires_queue_and_never_executes_locally(monkeypatch):
    from app.config import get_settings
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "api")
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setattr(sandbox, "local_verification", lambda: IsolationVerification("unavailable", "permission_denied"))
    settings = get_settings()
    monkeypatch.setattr(settings, "rq_async", False)
    with pytest.raises(RuntimeError, match="RQ_ASYNC"):
        sandbox.verify_sandbox_startup()
    monkeypatch.setattr(settings, "rq_async", True)
    caps = sandbox.verify_sandbox_startup()
    assert caps["execution_available"] is None
    assert caps["verification"]["status"] == "unverified"
    assert caps["verification"]["reason"] == "delegated_to_worker"
    with pytest.raises(SandboxUnavailable) as error:
        sandbox.require_sandbox()
    assert error.value.details["reason"] == "execution_delegated_to_worker"


def test_worker_and_lifespan_refuse_startup(monkeypatch):
    from app import main
    from app.workers import start
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "combined")
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setattr(sandbox, "local_verification", lambda: IsolationVerification("unavailable", "executable_missing"))
    with pytest.raises(RuntimeError, match="executable_missing"):
        start.main()
    async def enter():
        async with main.lifespan(None):
            raise AssertionError("lifespan must not start")
    with pytest.raises(RuntimeError, match="executable_missing"):
        asyncio.run(enter())


def test_rejected_report_never_claims_isolation(monkeypatch):
    from app.engine import runner
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "combined")
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "auto")
    monkeypatch.setattr(sandbox, "local_verification", lambda: IsolationVerification("unavailable", "permission_denied", 1))
    report = runner.run_operator("dot-product", rows=3, cols=3, inner=3,
                                 candidate_source="def dot_product(a, b): return 0")
    assert report.execution_status == "rejected"
    assert report.environment["sandbox"] == "not-executed"
    assert report.environment["sandbox_error_code"] == "sandbox_unavailable"
