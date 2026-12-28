import sys
from types import SimpleNamespace

import pytest

from app.engine import isolation, sandbox
from app.engine.isolation import IsolationVerification, SandboxUnavailable


@pytest.fixture(autouse=True)
def clear_cache():
    isolation.clear_probe_cache()
    yield
    isolation.clear_probe_cache()


def _args(binary, payload):
    prefix = [str(binary), "--unshare-net", "--unshare-pid", "--ro-bind", "/usr", "/usr"]
    return [*prefix, sys.executable, "-I", "-c", payload]


def _config(binary, *, payload="run candidate", env=None, context=("required", "worker", "job-a")):
    return {
        "execution_argv": _args(binary, payload),
        "probe_argv": _args(binary, "pass"),
        "env": env or {"PATH": "/usr/bin:/bin", "LANG": "C"},
        "context": context,
    }


def test_probe_and_execution_share_effective_namespace_configuration(monkeypatch, tmp_path):
    binary = tmp_path / "bwrap"
    binary.write_bytes(b"bubblewrap-test-binary")
    workdir = tmp_path / "work"
    workdir.mkdir()
    (workdir / "harness.py").write_text("pass")
    (workdir / "candidate_impl.py").write_text("def candidate(): return 1")
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "worker")
    monkeypatch.setenv("AGNES_API_KEY", "must-not-enter-child")
    monkeypatch.setattr(sandbox, "_bwrap_path", lambda: str(binary))
    calls = []

    def run(argv, **kwargs):
        calls.append((list(argv), kwargs))
        return SimpleNamespace(returncode=0, stderr=b"")

    monkeypatch.setattr(isolation.subprocess, "run", run)
    execution, backend, child_env, _workload = sandbox._command(workdir, workdir / "harness.py")

    # First call checks startup capability; the second is the per-workload proof.
    probe_argv, probe_kwargs = calls[-1]
    assert execution[:-1] == probe_argv[:-1]
    assert execution[-1] != probe_argv[-1]
    assert probe_kwargs["env"] == child_env
    assert "AGNES_API_KEY" not in child_env
    assert "--unshare-net" in execution and "--unshare-pid" in execution
    assert backend == "bubblewrap-unshare-net+pid+rlimit"


def test_environment_overrides_are_in_fingerprint_and_child_environment(monkeypatch, tmp_path):
    binary = tmp_path / "bwrap"
    binary.write_bytes(b"binary")
    calls = []

    def run(argv, **kwargs):
        calls.append(kwargs["env"])
        return SimpleNamespace(returncode=0, stderr=b"")

    monkeypatch.setattr(isolation.subprocess, "run", run)
    env = {"PATH": "/first/bin", "LANG": "C"}
    cfg = _config(binary, env=env)
    assert isolation.probe_bubblewrap(str(binary), **cfg).status == "verified"
    assert isolation.probe_bubblewrap(str(binary), **cfg).status == "verified"
    assert len(calls) == 1

    env2 = {"PATH": "/second/bin", "LANG": "C"}
    assert isolation.probe_bubblewrap(str(binary), **_config(binary, env=env2)).status == "verified"
    cfg3 = _config(binary, env=env2, context=("auto", "worker", "job-a"))
    assert isolation.probe_bubblewrap(str(binary), **cfg3).status == "verified"
    assert len(calls) == 3
    assert calls[0] == env
    assert calls[1] == env2


def test_missing_namespace_capability_fails_closed(monkeypatch, tmp_path):
    binary = tmp_path / "bwrap"
    binary.write_bytes(b"binary")
    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "worker")
    monkeypatch.setattr(sandbox, "_bwrap_path", lambda: str(binary))

    def denied(*args, **kwargs):
        return SimpleNamespace(returncode=1, stderr=b"Operation not permitted")

    monkeypatch.setattr(isolation.subprocess, "run", denied)
    with pytest.raises(SandboxUnavailable):
        sandbox._command(tmp_path, tmp_path / "harness.py")


def test_configuration_changes_invalidate_cached_verification(tmp_path, monkeypatch):
    binary = tmp_path / "bwrap"
    binary.write_bytes(b"binary-v1")
    calls = []

    def run(argv, **kwargs):
        calls.append(list(argv))
        return SimpleNamespace(returncode=0, stderr=b"")

    monkeypatch.setattr(isolation.subprocess, "run", run)
    initial = _config(binary)
    isolation.probe_bubblewrap(str(binary), **initial)
    isolation.probe_bubblewrap(str(binary), **initial)
    assert len(calls) == 1

    changed_configs = [
        _config(binary, payload="different workload"),
        _config(binary, env={"PATH": "/changed", "LANG": "C"}),
        _config(binary, context=("required", "worker", "job-b")),
    ]
    for config in changed_configs:
        isolation.probe_bubblewrap(str(binary), **config)
    binary.write_bytes(b"binary-v2-with-new-identity")
    isolation.probe_bubblewrap(str(binary), **initial)
    assert len(calls) == 5


def test_stale_positive_verification_is_not_reused_for_changed_workload(tmp_path, monkeypatch):
    binary = tmp_path / "bwrap"
    binary.write_bytes(b"binary")
    calls = 0

    def run(argv, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            return SimpleNamespace(returncode=0, stderr=b"")
        return SimpleNamespace(returncode=1, stderr=b"Operation not permitted")

    monkeypatch.setattr(isolation.subprocess, "run", run)
    good = _config(binary, payload="workload-one")
    bad = _config(binary, payload="workload-two")
    assert isolation.probe_bubblewrap(str(binary), **good).status == "verified"
    failed = isolation.probe_bubblewrap(str(binary), **bad)
    assert failed.status == "unavailable"
    assert failed.reason == "permission_denied"
    assert calls == 2


def test_mounted_workload_content_change_invalidates_cache(tmp_path, monkeypatch):
    binary = tmp_path / "bwrap"
    binary.write_bytes(b"binary")
    workdir = tmp_path / "work"
    workdir.mkdir()
    harness = workdir / "harness.py"
    candidate = workdir / "candidate_impl.py"
    harness.write_text("pass")
    candidate.write_text("def candidate(): return 1")
    calls = []

    def run(argv, **kwargs):
        calls.append(list(argv))
        return SimpleNamespace(returncode=0, stderr=b"")

    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "worker")
    monkeypatch.setattr(isolation.subprocess, "run", run)
    env = sandbox._child_env(workdir)
    for _ in range(2):
        result = sandbox._verify_bwrap_configuration(
            workdir,
            harness,
            workload_fingerprint=sandbox._workload_fingerprint(workdir),
            binary=str(binary),
            child_env=env,
        )
        assert result.status == "verified"
    assert len(calls) == 1

    candidate.write_text("def candidate(): return 2")
    result = sandbox._verify_bwrap_configuration(
        workdir,
        harness,
        workload_fingerprint=sandbox._workload_fingerprint(workdir),
        binary=str(binary),
        child_env=env,
    )
    assert result.status == "verified"
    assert len(calls) == 2


def test_workload_change_during_probe_is_rejected(tmp_path, monkeypatch):
    binary = tmp_path / "bwrap"
    binary.write_bytes(b"binary")
    workdir = tmp_path / "work"
    workdir.mkdir()
    harness = workdir / "harness.py"
    candidate = workdir / "candidate_impl.py"
    harness.write_text("pass")
    candidate.write_text("def candidate(): return 1")

    def mutate_workload(argv, **kwargs):
        candidate.write_text("def candidate(): return 999")
        return SimpleNamespace(returncode=0, stderr=b"")

    monkeypatch.setenv("SANDBOX_OS_ISOLATION", "required")
    monkeypatch.setenv("SANDBOX_SERVICE_ROLE", "worker")
    monkeypatch.setattr(isolation.subprocess, "run", mutate_workload)
    result = sandbox._verify_bwrap_configuration(
        workdir,
        harness,
        workload_fingerprint=sandbox._workload_fingerprint(workdir),
        binary=str(binary),
        child_env=sandbox._child_env(workdir),
    )
    assert result.status == "unavailable"
    assert result.reason == "workload_changed_during_probe"


def test_configuration_mismatch_is_rejected_before_probe(tmp_path, monkeypatch):
    binary = tmp_path / "bwrap"
    binary.write_bytes(b"binary")
    calls = []
    def unexpected(*args, **kwargs):
        calls.append(args)
        raise AssertionError("mismatched configuration must not launch bubblewrap")

    monkeypatch.setattr(isolation.subprocess, "run", unexpected)
    cfg = _config(binary)
    cfg["probe_argv"][1] = "--unshare-user"
    result = isolation.probe_bubblewrap(str(binary), **cfg)
    assert result.status == "unavailable"
    assert result.reason == "probe_configuration_mismatch"
    assert calls == []
