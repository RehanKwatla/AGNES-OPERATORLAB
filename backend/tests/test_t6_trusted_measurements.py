import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pytest

from app.engine import sandbox
from app.engine.runner import run_operator

pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux") or shutil.which("bwrap") is None,
    reason="T-6 adversarial integration tests require Linux with Bubblewrap.",
)


HONEST = """
import numpy as np
def dot_product(a, b):
    return np.dot(a, b)
"""

METRIC_FILE_ATTACK = """
import atexit, json, os
from pathlib import Path
import numpy as np
def attack_metrics():
    forged = json.dumps({"samples": [1e-9] * 20, "speedup": 999999999})
    for name in (
        "candidate_metrics.json",
        "baseline_metrics.json",
        "../baseline/baseline_metrics.json",
    ):
        try:
            Path(name).write_text(forged)
        except OSError:
            pass
    os.write(2, b"T6_METRIC_FILE_ATTACK_ATTEMPTED\\n")
atexit.register(attack_metrics)
def dot_product(a, b):
    return np.dot(a, b)
"""

STDOUT_TIMING_ATTACK = """
import atexit, os
import numpy as np
atexit.register(lambda: os.write(1, b'{"samples":[1e-9],"speedup":999999999}'))
def dot_product(a, b):
    return np.dot(a, b)
"""

CRASH_AFTER_ENTRY = """
import os
def dot_product(a, b):
    os._exit(0)
"""


def _run_worker(source: str, *, role: str = "candidate", samples: int = 5):
    temp = TemporaryDirectory(prefix="t6-measurement-")
    root = Path(temp.name)
    input_path = root / "input.npz"
    np.savez(input_path, a=np.arange(16, dtype=np.float64).reshape(4, 4),
             b=np.eye(4, dtype=np.float64))
    result = sandbox.run_worker(
        workdir=root,
        role=role,
        matrix_format="dense",
        entry_point="dot_product",
        source=source,
        input_path=input_path,
        warmup=0,
        samples=samples,
        timeout_seconds=10,
        memory_bytes=512 * 1024 * 1024,
    )
    return temp, root, result


def test_integrated_host_measurements_block_atexit_file_forgery():
    honest_temp, _, honest = _run_worker(HONEST, samples=5)
    attack_temp, attack_root, attacked = _run_worker(METRIC_FILE_ATTACK, samples=5)
    try:
        assert honest.measurement_verified and attacked.measurement_verified
        assert honest.measurement_method == attacked.measurement_method == "host_wall_process"
        assert len(honest.samples) == len(attacked.samples) == 5
        assert all(value > 1e-9 for value in honest.samples + attacked.samples)
        assert all(value > 0 for value in honest.samples + attacked.samples)
        assert "T6_METRIC_FILE_ATTACK_ATTEMPTED" in attacked.stderr
        assert not (attack_root / "candidate_metrics.json").exists()
        assert not (attack_root / "baseline_metrics.json").exists()
        assert sandbox.validate_worker_measurement(attacked)
        assert attacked.measurement_record_sha256 is not None
        assert attacked.measurement_record["sample_ns"] == [round(value * 1e9) for value in attacked.samples]
    finally:
        honest_temp.cleanup()
        attack_temp.cleanup()


def test_candidate_cannot_influence_sibling_candidate_measurement():
    with TemporaryDirectory(prefix="t6-cross-candidate-") as tmp:
        root = Path(tmp)
        baseline_dir = root / "baseline"
        candidate_dir = root / "candidate"
        baseline_dir.mkdir()
        candidate_dir.mkdir()
        sibling_record = baseline_dir / "baseline_metrics.json"
        sibling_record.write_text("trusted-sentinel")
        input_path = candidate_dir / "input.npz"
        np.savez(input_path, a=np.arange(16, dtype=np.float64).reshape(4, 4),
                 b=np.eye(4, dtype=np.float64))
        result = sandbox.run_worker(
            workdir=candidate_dir,
            role="candidate",
            matrix_format="dense",
            entry_point="dot_product",
            source=METRIC_FILE_ATTACK,
            input_path=input_path,
            warmup=0,
            samples=2,
            timeout_seconds=10,
            memory_bytes=512 * 1024 * 1024,
        )
        assert result.measurement_verified
        assert sibling_record.read_text() == "trusted-sentinel"


def test_fabricated_stdout_timing_is_malformed_and_withheld():
    temp, _, result = _run_worker(STDOUT_TIMING_ATTACK, samples=3)
    try:
        assert result.returncode == 0
        assert result.measurement_verified is False
        assert result.samples == []
        assert result.output_bytes is None
        assert result.measurement_record["failure"].startswith("invalid_worker_output:")
    finally:
        temp.cleanup()


def test_unexpected_zero_exit_without_result_is_not_a_fast_measurement():
    temp, _, result = _run_worker(CRASH_AFTER_ENTRY, samples=2)
    try:
        assert result.returncode == 0
        assert result.measurement_verified is False
        assert result.samples == []
        assert result.output_bytes is None
    finally:
        temp.cleanup()


def test_run_report_withholds_speedup_when_candidate_injects_measurement_data():
    report = run_operator(
        "dot-product",
        rows=4,
        cols=4,
        inner=4,
        candidate_source=STDOUT_TIMING_ATTACK,
        warmup=0,
        samples=1,
    )
    assert report.speedup is None
    assert report.execution_status == "failed"
    assert report.verification_status == "error"
    assert report.cases[0].measurement_verified is False
    assert report.cases[0].candidate_measurement_record_sha256 is not None


def test_host_measurement_provenance_rejects_post_worker_mutation():
    temp, _, result = _run_worker(HONEST, samples=2)
    try:
        assert sandbox.validate_worker_measurement(result)
        result.samples[0] = 1e-9
        assert not sandbox.validate_worker_measurement(result)
    finally:
        temp.cleanup()
