import asyncio

import pytest

from app.engine import isolation, sandbox
from app.engine.isolation import IsolationVerification, SandboxUnavailable


@pytest.fixture(autouse=True)
def reset_probe_cache():
    isolation.clear_probe_cache()
    yield
    isolation.clear_probe_cache()


def test_required_startup_and_auto_execution_fail_closed(monkeypatch, tmp_path):
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "combined")
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setattr(sandbox, "local_verification", lambda: IsolationVerification("unavailable", "permission_denied", 1))
    with pytest.raises(RuntimeError, match="SANDBOX_OS_ISOLATION=required"):
        sandbox.verify_sandbox_startup()
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "auto")
    assert sandbox.verify_sandbox_startup()["execution_available"] is False
    monkeypatch.setattr(sandbox, "_verify_worker_configuration", lambda *args, **kwargs: IsolationVerification("unavailable", "permission_denied", 1))
    sandbox._prepare_worker_workspace(tmp_path)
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


def test_startup_runs_one_profile_probe_and_candidate_entry_has_its_own_exact_probe(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "combined")
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setattr(
        sandbox,
        "local_verification",
        lambda: calls.append("startup") or IsolationVerification("verified", "profile_passed", 0),
    )
    caps = sandbox.verify_sandbox_startup()
    assert caps["execution_available"] is True
    assert calls == ["startup"]

    monkeypatch.setattr(
        sandbox,
        "_verify_worker_configuration",
        lambda *args, **kwargs: calls.append("exact_launch") or IsolationVerification("unavailable", "blocked", 1),
    )
    monkeypatch.setattr(sandbox, "require_sandbox", lambda: (_ for _ in ()).throw(AssertionError("configuration-only gate used")))
    harness = tmp_path / "harness.py"
    harness.write_text("pass", encoding="utf-8")
    sandbox._prepare_worker_workspace(tmp_path)
    with pytest.raises(SandboxUnavailable) as error:
        sandbox._command(tmp_path, harness, execution_context=(64 * 1024 * 1024, 5, 1024 * 1024, 64))
    assert error.value.details["reason"] == "blocked"
    assert calls == ["startup", "exact_launch"]


def test_api_role_startup_reports_delegation_without_local_execution_probe(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "api")
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    settings = get_settings()
    monkeypatch.setattr(settings, "rq_async", True)
    monkeypatch.setattr(sandbox, "local_verification", lambda: (_ for _ in ()).throw(AssertionError("API must delegate")))
    caps = sandbox.verify_sandbox_startup(role="api")
    assert caps["role"] == "api"
    assert caps["execution_available"] is None
    assert caps["verification"]["reason"] == "delegated_to_worker"


def test_rejected_report_never_claims_isolation(monkeypatch):
    from app.engine import runner
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "combined")
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "auto")
    monkeypatch.setattr(sandbox, "local_verification", lambda: IsolationVerification("unavailable", "permission_denied", 1))
    monkeypatch.setattr(sandbox, "_verify_worker_configuration", lambda *args, **kwargs: IsolationVerification("unavailable", "permission_denied", 1))
    report = runner.run_operator("dot-product", rows=3, cols=3, inner=3,
                                 candidate_source="def dot_product(a, b): return 0")
    assert report.execution_status == "rejected"
    assert report.environment["sandbox"] == "not-executed"
    assert report.environment["sandbox_error_code"] == "sandbox_unavailable"
