import sys
from types import SimpleNamespace

import pytest

from app.engine import isolation, sandbox, worker_security
from app.engine.isolation import IsolationVerification, SandboxUnavailable


@pytest.fixture(autouse=True)
def clear_cache():
    isolation.clear_probe_cache()
    yield
    isolation.clear_probe_cache()


def _restricted_config(binary, *, env=None, context=("job-a", "required", "worker"), payload="worker"):
    prefix = [str(binary), "-I", "-c"]
    return {
        "execution_argv": [*prefix, payload],
        "probe_argv": [*prefix, "security probe"],
        "env": env or {"PATH": "/usr/bin:/bin", "LANG": "C"},
        "context": context,
    }


def test_probe_and_execution_share_exact_worker_launch_prefix_and_preexec(monkeypatch, tmp_path):
    harness = tmp_path / "harness.py"
    harness.write_text("pass", encoding="utf-8")
    (tmp_path / "candidate_impl.py").write_text("def candidate(): return 1", encoding="utf-8")
    sandbox._prepare_worker_workspace(tmp_path)
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "worker")
    monkeypatch.setenv("AGNES_API_KEY", "must-not-enter-child")
    monkeypatch.setattr(sandbox, "require_sandbox", lambda: worker_security.PROFILE_NAME)
    calls = []
    original = isolation.probe_restricted_worker

    def capture(binary, **kwargs):
        calls.append((binary, kwargs))
        return original(binary, **kwargs)

    monkeypatch.setattr(sandbox, "probe_restricted_worker", capture)
    command, backend, env, _ = sandbox._command(
        tmp_path,
        harness,
        execution_context=(512 * 1024 * 1024, 6, 32 * 1024 * 1024, 256),
    )
    assert backend == worker_security.PROFILE_NAME
    assert calls
    _binary, config = calls[-1]
    assert command[:-1] == config["execution_argv"][:-1]
    assert config["execution_argv"][:-1] == config["probe_argv"][:-1]
    assert config["execution_argv"][-1] != config["probe_argv"][-1]
    assert config["preexec_fn"] is not None
    assert env == config["env"]
    assert "AGNES_API_KEY" not in env
    assert env["TMPDIR"] == str(tmp_path / "worker-tmp")


def test_environment_overrides_and_security_context_change_probe_cache(monkeypatch, tmp_path):
    binary = tmp_path / "python"
    binary.write_bytes(b"worker executable v1")
    calls = []

    def run(argv, **kwargs):
        calls.append((list(argv), kwargs["env"], kwargs.get("pass_fds")))
        return SimpleNamespace(returncode=0, stderr=b"")

    monkeypatch.setattr(isolation.subprocess, "run", run)
    noop = lambda: None
    base = _restricted_config(binary)
    kwargs = {**base, "preexec_fn": noop}
    assert isolation.probe_restricted_worker(str(binary), **kwargs).status == "verified"
    assert isolation.probe_restricted_worker(str(binary), **kwargs).status == "verified"
    assert len(calls) == 1
    changed_env = {**base, "env": {"PATH": "/changed", "LANG": "C"}}
    isolation.probe_restricted_worker(str(binary), **{**changed_env, "preexec_fn": noop})
    changed_context = {**base, "context": ("job-b", "required", "worker")}
    isolation.probe_restricted_worker(str(binary), **{**changed_context, "preexec_fn": noop})
    binary.write_bytes(b"worker executable v2")
    isolation.probe_restricted_worker(str(binary), **kwargs)
    assert len(calls) == 4
    assert calls[1][1] == changed_env["env"]


def test_changed_effective_profile_cannot_reuse_positive_cache(monkeypatch, tmp_path):
    binary = tmp_path / "python"
    binary.write_bytes(b"worker executable")
    calls = 0

    def run(argv, **kwargs):
        nonlocal calls
        calls += 1
        return SimpleNamespace(returncode=0 if calls == 1 else 1, stderr=b"denied")

    monkeypatch.setattr(isolation.subprocess, "run", run)
    one = _restricted_config(binary, context=("job-one", worker_security.security_profile_identity()))
    two = _restricted_config(binary, context=("job-two", worker_security.security_profile_identity()))
    assert isolation.probe_restricted_worker(str(binary), **one, preexec_fn=lambda: None).status == "verified"
    result = isolation.probe_restricted_worker(str(binary), **two, preexec_fn=lambda: None)
    assert result.status == "unavailable"
    assert result.reason == "restricted_worker_profile_failed"
    assert calls == 2


def test_missing_security_primitive_fails_closed(monkeypatch, tmp_path):
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "worker")
    monkeypatch.setattr(sandbox, "local_verification", lambda: IsolationVerification("unavailable", "landlock_unavailable"))
    with pytest.raises(SandboxUnavailable, match="OS-isolated execution"):
        sandbox.require_sandbox()


def test_workload_change_during_probe_invalidates_verification(monkeypatch, tmp_path):
    harness = tmp_path / "harness.py"
    candidate = tmp_path / "candidate_impl.py"
    harness.write_text("pass", encoding="utf-8")
    candidate.write_text("def candidate(): return 1", encoding="utf-8")
    sandbox._prepare_worker_workspace(tmp_path)

    def mutate(*args, **kwargs):
        candidate.write_text("def candidate(): return 2", encoding="utf-8")
        return IsolationVerification("verified", "restricted_worker_profile_passed", 0)

    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "worker")
    monkeypatch.setattr(sandbox, "probe_restricted_worker", mutate)
    result = sandbox._verify_worker_configuration(
        tmp_path,
        harness,
        workload_fingerprint=sandbox._workload_fingerprint(tmp_path),
        memory_bytes=512 * 1024 * 1024,
        cpu_seconds=6,
    )
    assert result.status == "unavailable"
    assert result.reason == "workload_changed_during_probe"


def test_probe_configuration_mismatch_fails_before_launch(monkeypatch, tmp_path):
    binary = tmp_path / "python"
    binary.write_bytes(b"worker executable")
    calls = []

    def run(*args, **kwargs):
        calls.append(args)
        raise AssertionError("mismatched launch profile must not be probed")

    monkeypatch.setattr(isolation.subprocess, "run", run)
    config = _restricted_config(binary)
    config["probe_argv"][1] = "-X"
    result = isolation.probe_restricted_worker(str(binary), **config, preexec_fn=lambda: None)
    assert result.status == "unavailable"
    assert result.reason == "probe_configuration_mismatch"
    assert not calls
