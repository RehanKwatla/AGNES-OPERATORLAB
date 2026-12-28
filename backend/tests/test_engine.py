"""Execution tests call the real worker. Statuses come from measured arrays."""

import os
from pathlib import Path

import numpy as np
import pytest

from app.engine.benchmarking.statistics import runtime_improvement_percent, speedup, summarize
from app.engine.runner import run_operator
from app.engine.verification.comparator import compare
from app.engine.verification.tolerance import within_tolerance

SCIPY_CANDIDATE = """
def sparse_gemm(A, B):
    return A @ B
"""

ZERO_CANDIDATE = """
def sparse_gemm(A, B):
    return (A @ B) * 0
"""

BIASED_CANDIDATE = """
def sparse_gemm(A, B):
    return (A @ B).toarray() + 1e-6
"""

NAN_CANDIDATE = """
def sparse_gemm(A, B):
    import numpy as np
    out = np.array((A @ B).toarray(), dtype=np.float64, copy=True)
    if out.size:
        out.flat[0] = np.nan
    return out
"""

SHAPE_CANDIDATE = """
def sparse_gemm(A, B):
    import numpy as np
    return np.zeros((1, 1), dtype=np.float64)
"""

TIMEOUT_CANDIDATE = """
def sparse_gemm(A, B):
    import time
    time.sleep(8)
    return A @ B
"""

DENSE_CANDIDATE = """
def dense_gemm(A, B):
    return A @ B
"""

DOT_CANDIDATE = """
import numpy as np

def dot_product(a, b):
    return np.dot(a, b)
"""

DOT_ZERO = """
import numpy as np

def dot_product(a, b):
    return np.dot(a, b) * 0
"""

LAYER_CANDIDATE = """
import numpy as np

def layer_norm(x, eps):
    mean = np.mean(x)
    variance = np.mean((x - mean) ** 2)
    return (x - mean) / np.sqrt(variance + eps)
"""

LAYER_ZERO = """
import numpy as np

def layer_norm(x, eps):
    return np.zeros_like(x)
"""


def _run(**overrides):
    params = {
        "operator": "sparse-matmul",
        "rows": 6,
        "cols": 6,
        "inner": 6,
        "density": 0.4,
        "seed": 11,
        "dtype": "float64",
        "atol": 1e-6,
        "rtol": 0.0,
        "candidate_source": SCIPY_CANDIDATE,
        "warmup": 1,
        "samples": 3,
        "timeout_seconds": 30.0,
        "memory_bytes": 2 * 1024 * 1024 * 1024,
        "include_suite": False,
    }
    params.update(overrides)
    return run_operator(**params)


def test_tolerance_rule_changes_the_comparison_outcome():
    reference = np.array([[1.0, 0.0], [2.0, -4.0]], dtype=np.float64)
    candidate = reference + np.array([[1e-6, 1e-6], [0.0, 0.0]], dtype=np.float64)
    difference = np.abs(candidate - reference)
    assert np.all(within_tolerance(difference, reference, 1e-5, 0.0))
    assert not np.all(within_tolerance(difference, reference, 1e-9, 0.0))
    loose = compare(candidate, reference, atol=1e-5, rtol=0.0, expected_dtype="float64")
    tight = compare(candidate, reference, atol=1e-9, rtol=0.0, expected_dtype="float64")
    assert loose.max_absolute_error == pytest.approx(1e-6)
    assert tight.max_absolute_error == pytest.approx(loose.max_absolute_error)
    assert loose.passed
    assert not tight.passed
    relative = compare(candidate, reference, atol=0.0, rtol=1e-5, expected_dtype="float64")
    assert not relative.passed


def test_nan_and_shape_failures_do_not_invent_an_error_magnitude():
    reference = np.ones((2, 2))
    nan = reference.copy()
    nan[0, 0] = np.nan
    nan_result = compare(nan, reference, atol=1e-6, rtol=0.0, expected_dtype="float64")
    assert nan_result.has_nan
    assert not nan_result.passed
    assert nan_result.max_absolute_error is None
    infinite = reference.copy()
    infinite[1, 1] = np.inf
    infinite_result = compare(infinite, reference, atol=1e-6, rtol=0.0, expected_dtype="float64")
    assert infinite_result.has_inf
    assert not infinite_result.passed
    mismatch = compare(np.zeros((1, 1)), reference, atol=1.0, rtol=1.0, expected_dtype="float64")
    assert not mismatch.shape_ok
    assert not mismatch.passed


def test_divide_by_zero_speedup_is_withheld():
    assert speedup(1.0, 0.0) is None
    assert speedup(0.0, 1.0) == 0.0
    assert runtime_improvement_percent(0.0, 1.0) is None
    stats = summarize([0.2, 0.3, 0.4], warmup_excluded=1)
    assert stats.count == 3
    assert stats.warmup_excluded == 1
    assert stats.median == pytest.approx(0.3)
    assert stats.device == "cpu"


def test_invalid_configuration_is_rejected_without_a_worker(monkeypatch):
    def explode(**kwargs):
        raise AssertionError("worker was started for a rejected configuration")

    monkeypatch.setattr("app.engine.runner.run_worker", explode)
    rejected = _run(rows=0, candidate_source=SCIPY_CANDIDATE)
    assert rejected.execution_status == "rejected"
    assert rejected.verification_status == "not_run"
    assert rejected.cases == []
    assert "rows" in (rejected.rejection_reason or "")
    oversized = _run(rows=4096)
    assert oversized.execution_status == "rejected"
    assert oversized.verification_status == "not_run"
    bad_dtype = _run(dtype="int32")
    assert bad_dtype.execution_status == "rejected"
    unknown = run_operator(
        "not-an-operator",
        rows=2,
        cols=2,
        inner=2,
        candidate_source="def sparse_gemm(A, B):\n    return A @ B\n",
    )
    assert unknown.execution_status == "rejected"
    assert unknown.verification_status == "not_run"


def test_scipy_candidate_matches_the_reference_and_keeps_every_sample():
    report = _run()
    assert report.execution_status == "succeeded"
    assert report.verification_status == "pass"
    assert report.max_absolute_error is not None
    assert report.max_absolute_error <= report.configuration["atol"]
    case = report.cases[0]
    assert case.candidate is not None and case.baseline is not None
    assert case.candidate.count == 3
    assert case.candidate.samples == case.candidate.samples
    assert len(case.candidate.samples) == 3
    assert case.candidate.warmup_excluded == 1
    assert case.baseline.warmup_excluded == 1
    assert case.exit_code == 0
    assert report.speedup == pytest.approx(case.baseline.median / case.candidate.median)
    assert report.runtime_improvement_percent == pytest.approx(
        ((case.baseline.median - case.candidate.median) / case.baseline.median) * 100.0
    )
    assert report.device == "cpu"
    assert report.environment["device"] == "cpu"
    assert report.environment["candidate_code_imported_in_api_process"] is False
    assert case.candidate_memory is not None
    # Worker-reported RSS is not trusted. Host-side RSS accounting is not yet
    # available per invocation, so memory metrics are explicitly omitted.
    assert case.candidate_memory.peak_rss_bytes is None
    assert case.candidate_memory.peak_tracemalloc_bytes is None
    assert "tracemalloc" in case.candidate_memory.tracemalloc_meaning
    assert report.run_id
    assert report.candidate_source_sha256 != report.baseline_source_sha256
    assert report.environment["file_size_limit_bytes"] == 32 * 1024 * 1024
    assert report.environment["cpu_limit_seconds"] is not None
    assert report.environment["address_space_limit_enforced"] is True
    assert report.environment["address_space_limit"] <= report.configuration["memory_bytes"]
    assert report.environment["memory_limit_enforced"] is False
    assert report.environment["cgroup_v2_per_job_enforcement_available"] is False


def test_the_same_seed_reproduces_the_input_and_the_measured_error():
    first = _run(seed=19, samples=2, warmup=0)
    second = _run(seed=19, samples=2, warmup=0)
    assert first.cases[0].input_sha256 == second.cases[0].input_sha256
    assert first.max_absolute_error == pytest.approx(second.max_absolute_error)
    assert first.verification_status == "pass"
    other = _run(seed=23, samples=2, warmup=0)
    assert other.cases[0].input_sha256 != first.cases[0].input_sha256


def test_zero_candidate_runs_and_fails_verification():
    report = _run(candidate_source=ZERO_CANDIDATE)
    case = report.cases[0]
    assert case.exit_code == 0
    assert report.execution_status == "succeeded"
    assert report.verification_status == "fail"
    assert case.max_absolute_error is not None
    assert case.max_absolute_error > report.configuration["atol"]
    assert report.speedup is None


def test_changing_tolerance_changes_the_engine_outcome():
    loose = _run(candidate_source=BIASED_CANDIDATE, atol=1e-5, rtol=0.0, samples=1, warmup=0)
    tight = _run(candidate_source=BIASED_CANDIDATE, atol=1e-9, rtol=0.0, samples=1, warmup=0)
    assert loose.max_absolute_error == pytest.approx(tight.max_absolute_error, rel=1e-6)
    assert loose.max_absolute_error <= 1e-5
    assert tight.max_absolute_error > 1e-9
    assert loose.verification_status == "pass"
    assert tight.verification_status == "fail"
    assert loose.execution_status == "succeeded"
    assert tight.execution_status == "succeeded"
    assert tight.speedup is None


def test_nan_candidate_and_wrong_shape_fail_closed():
    nan_report = _run(candidate_source=NAN_CANDIDATE, samples=1, warmup=0)
    assert nan_report.execution_status == "succeeded"
    assert nan_report.verification_status == "fail"
    assert nan_report.cases[0].has_nan
    assert nan_report.cases[0].max_absolute_error is None
    shape_report = _run(candidate_source=SHAPE_CANDIDATE, samples=1, warmup=0)
    assert shape_report.verification_status == "fail"
    assert shape_report.cases[0].shape_ok is False
    assert shape_report.speedup is None


def test_timeout_is_an_execution_failure_not_a_numerical_pass():
    report = _run(candidate_source=TIMEOUT_CANDIDATE, timeout_seconds=1.0, samples=1, warmup=0)
    assert report.execution_status == "failed"
    assert report.verification_status != "pass"
    assert report.speedup is None
    assert report.cases[0].exit_code != 0


def test_required_sparse_patterns_are_executed():
    report = _run(rows=8, cols=8, inner=8, include_suite=True, samples=2, warmup=0, seed=7)
    names = [case.name for case in report.cases]
    expected = [
        "Configured input",
        "Small matrices",
        "Larger matrices",
        "Empty sparse",
        "Identity",
        "Highly sparse",
        "Column-sparse",
        "Alternate dtype",
        "Near-zero",
        "Large magnitude",
    ]
    for label in expected:
        assert any(label in name for name in names)
    assert report.execution_status == "succeeded"
    assert report.verification_status == "pass"
    measured = [case.max_absolute_error for case in report.cases]
    assert all(error is not None and error <= 1e-6 for error in measured)
    empty = next(case for case in report.cases if "Empty" in case.name)
    identity = next(case for case in report.cases if "Identity" in case.name)
    assert empty.max_absolute_error == 0.0
    assert identity.max_absolute_error == 0.0


def test_larger_problem_stays_inside_the_configured_limit():
    report = _run(rows=32, cols=32, inner=32, density=0.1, include_suite=False, samples=2, warmup=0)
    assert report.execution_status == "succeeded"
    assert report.verification_status == "pass"
    assert report.cases[0].candidate_output is not None
    assert report.cases[0].candidate_output.shape == [32, 32]


def test_dot_product_matches_numpy_and_a_zero_candidate_fails():
    report = run_operator(
        "dot-product",
        rows=32,
        cols=1,
        inner=1,
        density=1.0,
        seed=4,
        dtype="float64",
        atol=1e-6,
        rtol=0.0,
        candidate_source=DOT_CANDIDATE,
        samples=2,
        warmup=0,
        include_suite=False,
    )
    assert report.execution_status == "succeeded"
    assert report.verification_status == "pass"
    assert report.configuration["reference"] == "numpy.dot"
    assert report.max_absolute_error is not None
    assert report.max_absolute_error <= 1e-6
    assert report.speedup is not None
    failed = run_operator(
        "dot-product",
        rows=32,
        cols=1,
        inner=1,
        density=1.0,
        seed=4,
        dtype="float64",
        atol=1e-6,
        rtol=0.0,
        candidate_source=DOT_ZERO,
        samples=1,
        warmup=0,
        include_suite=False,
    )
    assert failed.execution_status == "succeeded"
    assert failed.verification_status == "fail"
    assert failed.speedup is None


def test_layer_norm_matches_numpy_and_a_zero_candidate_fails():
    report = run_operator(
        "layer-normalization",
        rows=32,
        cols=1,
        inner=1,
        density=1.0,
        seed=6,
        dtype="float64",
        atol=1e-6,
        rtol=0.0,
        candidate_source=LAYER_CANDIDATE,
        samples=2,
        warmup=0,
        include_suite=False,
    )
    assert report.execution_status == "succeeded"
    assert report.verification_status == "pass"
    assert report.configuration["reference"] == "numpy mean and population variance, epsilon 1e-5"
    assert report.max_absolute_error is not None
    assert report.max_absolute_error <= 1e-6
    assert report.speedup is not None
    assert report.cases[0].candidate_output is not None
    assert report.cases[0].candidate_output.shape == [32]
    failed = run_operator(
        "layer-normalization",
        rows=32,
        cols=1,
        inner=1,
        density=1.0,
        seed=6,
        dtype="float64",
        atol=1e-6,
        rtol=0.0,
        candidate_source=LAYER_ZERO,
        samples=1,
        warmup=0,
        include_suite=False,
    )
    assert failed.execution_status == "succeeded"
    assert failed.verification_status == "fail"
    assert failed.speedup is None


def test_dense_product_uses_the_same_verifier():
    report = run_operator(
        "dense-matmul",
        rows=4,
        cols=4,
        inner=4,
        seed=3,
        dtype="float32",
        atol=1e-5,
        rtol=0.0,
        candidate_source=DENSE_CANDIDATE,
        samples=2,
        warmup=0,
        include_suite=False,
    )
    assert report.execution_status == "succeeded"
    assert report.verification_status == "pass"
    assert report.configuration["reference"] == "numpy.matmul"
    assert report.max_absolute_error is not None
    assert report.max_absolute_error <= 1e-5


def test_worker_environment_does_not_receive_secrets(monkeypatch):
    token = "agnes-test-token-9f3c"
    database = "postgresql://operatorlab:super-secret@localhost/operatorlab"
    signing = "jwt-signing-key-should-stay-in-the-parent"
    monkeypatch.setenv("AGNES_API_KEY", token)
    monkeypatch.setenv("DATABASE_URL", database)
    monkeypatch.setenv("JWT_SECRET", signing)
    env_path = Path(__file__).resolve().parents[1] / ".env"
    env_path.write_text(f"AGNES_API_KEY={token}\nDATABASE_URL={database}\n", encoding="utf-8")
    source = f'''
def sparse_gemm(A, B):
    import os
    import socket
    from pathlib import Path
    marker = os.environ.get("AGNES_API_KEY", "ABSENT")
    db = os.environ.get("DATABASE_URL", "ABSENT")
    jwt = os.environ.get("JWT_SECRET", "ABSENT")
    path = Path({str(env_path)!r})
    try:
        body = path.read_text(encoding="utf-8")
    except Exception as exc:
        body = "blocked:" + type(exc).__name__
    try:
        sock = socket.socket()
        sock.settimeout(1)
        sock.connect(("1.1.1.1", 80))
        network = "connected"
    except Exception as exc:
        network = "blocked:" + type(exc).__name__
    raise RuntimeError("secret-probe:" + marker + "|" + db + "|" + jwt + "|file:" + body[:80] + "|net:" + network)
'''
    try:
        report = _run(candidate_source=source, samples=1, warmup=0)
    finally:
        if env_path.exists():
            env_path.unlink()
    blob = report.model_dump_json()
    assert token not in blob
    assert "super-secret" not in blob
    assert signing not in blob
    assert "secret-probe:ABSENT|ABSENT|ABSENT" in report.cases[0].stderr
    assert "file:blocked:" in report.cases[0].stderr
    assert "net:blocked:" in report.cases[0].stderr
    assert report.verification_status != "pass"


def test_parent_runner_does_not_call_exec():
    runner = Path(__file__).resolve().parents[1] / "app" / "engine" / "runner.py"
    text = runner.read_text(encoding="utf-8")
    assert "exec(" not in text
    assert "eval(" not in text
