import json
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pytest

from app.engine import sandbox
from app.engine.runner import run_operator

pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux"),
    reason="T-6 adversarial integration tests require the Linux worker boundary.",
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
        assert honest.measurement_status == attacked.measurement_status == "MEASUREMENT_VERIFIED"
        assert len(attacked.resource_usage_samples or []) == 5
        assert attacked.measurement_record["resource_accounting_method"] == "wait4_rusage"
        assert all(item["peak_rss_bytes"] > 0 for item in attacked.resource_usage_samples)
        assert attacked.measurement_record["execution_identity"] != honest.measurement_record["execution_identity"]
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
        assert result.measurement_verified, result.stderr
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


def test_candidate_clock_replacement_cannot_change_parent_timing():
    source = r'''
import time, os
import numpy as np
time.perf_counter_ns = lambda: 1
def dot_product(a, b):
    os.write(2, ('CANDIDATE_CLOCK=' + str(time.perf_counter_ns()) + '\n').encode())
    return np.dot(a, b)
'''
    temp, _, result = _run_worker(source, samples=3)
    try:
        assert result.measurement_verified
        assert result.measurement_status == "MEASUREMENT_VERIFIED"
        assert "CANDIDATE_CLOCK=1" in result.stderr
        assert all(value > 1e-9 for value in result.samples)
        assert result.measurement_record["sample_ns"] == [round(value * 1e9) for value in result.samples]
    finally:
        temp.cleanup()


def test_candidate_cannot_signal_parent_measurement_process():
    source = r'''
import os, signal
import numpy as np
def dot_product(a, b):
    try:
        os.kill(os.getppid(), signal.SIGKILL)
    except OSError as exc:
        os.write(2, ('PARENT_SIGNAL_DENIED=' + str(exc.errno) + '\n').encode())
    else:
        raise RuntimeError('parent_signal_succeeded')
    return np.dot(a, b)
'''
    temp, _, result = _run_worker(source, samples=1)
    try:
        assert result.measurement_verified, result.stderr
        assert "PARENT_SIGNAL_DENIED=1" in result.stderr
    finally:
        temp.cleanup()


def test_candidate_cannot_read_parent_measurement_memory_or_proc_metadata():
    source = r'''
import ctypes, errno, os
import numpy as np
def dot_product(a, b):
    parent = os.getppid()
    blocked = []
    for path in (f'/proc/{parent}/mem', f'/proc/{parent}/maps', f'/proc/{parent}/environ'):
        try:
            open(path, 'rb')
        except OSError:
            blocked.append(path)
        else:
            raise RuntimeError('parent_proc_read_succeeded:' + path)
    libc = ctypes.CDLL(None, use_errno=True)
    result = libc.ptrace(16, parent, 0, 0)
    if result == -1 and ctypes.get_errno() == errno.EPERM:
        blocked.append('ptrace')
    else:
        raise RuntimeError('ptrace_parent_succeeded')
    os.write(2, ('PARENT_ACCESS_BLOCKED=' + str(len(blocked)) + '\n').encode())
    return np.dot(a, b)
'''
    temp, _, result = _run_worker(source, samples=1)
    try:
        assert result.measurement_verified, result.stderr
        assert "PARENT_ACCESS_BLOCKED=4" in result.stderr
    finally:
        temp.cleanup()


def test_discovered_output_path_is_not_a_writable_metrics_record():
    source = r'''
import os
from pathlib import Path
import numpy as np
def dot_product(a, b):
    targets = [p for p in Path('.').iterdir() if p.name.startswith('stdout-')]
    assert len(targets) == 1
    try:
        targets[0].write_bytes(b'forged metrics')
    except OSError:
        os.write(2, b'DISCOVERED_OUTPUT_PATH_READONLY\n')
    else:
        raise RuntimeError('output_path_writable_by_candidate')
    return np.dot(a, b)
'''
    temp, _, result = _run_worker(source, samples=1)
    try:
        assert result.measurement_verified, result.stderr
        assert "DISCOVERED_OUTPUT_PATH_READONLY" in result.stderr
        assert sandbox.validate_worker_measurement(result)
    finally:
        temp.cleanup()


def test_candidate_reported_resource_telemetry_is_not_authoritative():
    source = r'''
import os
import numpy as np
def dot_product(a, b):
    os.write(2, b'FORGED_CPU=0 FORGED_RSS=1\n')
    return np.dot(a, b)
'''
    temp, _, result = _run_worker(source, samples=1)
    try:
        assert result.measurement_verified
        assert "FORGED_CPU=0 FORGED_RSS=1" in result.stderr
        usage = result.measurement_record["resource_usage_samples"][0]
        assert usage["peak_rss_bytes"] > 1
        assert "FORGED_CPU" not in json.dumps(usage)
    finally:
        temp.cleanup()


def test_kernel_resource_accounting_is_parent_collected_and_persisted():
    temp, _, result = _run_worker(HONEST, samples=2)
    try:
        assert result.measurement_verified
        assert len(result.resource_usage_samples or []) == 2
        assert result.ru_maxrss is not None and result.ru_maxrss > 0
        for usage in result.resource_usage_samples:
            assert usage["user_cpu_seconds"] >= 0
            assert usage["system_cpu_seconds"] >= 0
            assert usage["peak_rss_bytes"] > 0
        assert sandbox.validate_worker_measurement(result)
    finally:
        temp.cleanup()


def test_measurement_state_and_publication_require_verified_provenance():
    report = run_operator(
        "dot-product", rows=4, cols=4, inner=4,
        candidate_source=HONEST, warmup=1, samples=2,
    )
    case = report.cases[0]
    assert case.measurement_status == "MEASUREMENT_VERIFIED"
    assert case.measurement_verified is True
    assert report.speedup is not None
    assert case.trusted_resource_usage["candidate"]


def test_persisted_case_cannot_publish_speedup_without_explicit_verified_state():
    from app.engine.benchmarking.provenance import has_trusted_case_measurements

    case = {
        "measurement_method": "host_wall_process",
        "measurement_verified": True,
        "reference_measurement_record_sha256": "a" * 64,
        "baseline_measurement_record_sha256": "b" * 64,
        "candidate_measurement_record_sha256": "c" * 64,
    }
    assert not has_trusted_case_measurements([case])
    case["measurement_status"] = "MEASUREMENT_VERIFIED"
    assert has_trusted_case_measurements([case])


def test_trusted_run_identity_is_unique_across_repeated_executions():
    first_temp, _, first = _run_worker(HONEST, samples=1)
    second_temp, _, second = _run_worker(HONEST, samples=1)
    try:
        assert first.measurement_verified and second.measurement_verified
        assert first.measurement_record["execution_identity"] != second.measurement_record["execution_identity"]
        assert first.measurement_id != second.measurement_id
        assert first.measurement_record["input_sha256"] == second.measurement_record["input_sha256"]
        assert first.measurement_record["source_sha256"] == second.measurement_record["source_sha256"]
        assert len(first.measurement_record["sample_ns"]) == len(second.measurement_record["sample_ns"]) == 1
    finally:
        first_temp.cleanup()
        second_temp.cleanup()


def test_worker_parent_crash_kills_candidate_via_parent_death_signal():
    with TemporaryDirectory(prefix="t6-parent-death-") as tmp:
        root = Path(tmp)
        workdir = root / "job"
        workdir.mkdir()
        input_path = workdir / "input.npz"
        np.savez(input_path, a=np.eye(2), b=np.eye(2))
        controller = root / "controller.py"
        candidate_source = (
            "import time\nimport numpy as np\n"
            "def dot_product(a,b):\n"
            " time.sleep(60)\n return np.dot(a,b)\n"
        )
        controller.write_text(
            "from pathlib import Path\n"
            "from app.engine.sandbox import run_worker\n"
            f"result = run_worker(workdir=Path({str(workdir)!r}), role='candidate', matrix_format='dense', "
            f"entry_point='dot_product', source={candidate_source!r}, "
            f"input_path=Path({str(input_path)!r}), warmup=0, samples=1, timeout_seconds=90, "
            "memory_bytes=512*1024*1024)\n"
            "print('RESULT', result.measurement_status, result.stderr, result.measurement_record)\n",
            encoding="utf-8",
        )
        controller_proc = subprocess.Popen(
            [sys.executable, str(controller)], stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        children_path = Path(f"/proc/{controller_proc.pid}/task/{controller_proc.pid}/children")
        deadline = time.monotonic() + 15
        worker_pid = None
        while time.monotonic() < deadline:
            if controller_proc.poll() is not None:
                output, error = controller_proc.communicate()
                pytest.fail(
                    "controller exited before candidate entered workload: "
                    + output.decode(errors="replace") + error.decode(errors="replace")
                )
            try:
                child_pids = children_path.read_text(encoding="ascii").split()
                if child_pids:
                    worker_pid = int(child_pids[-1])
                    break
            except OSError:
                pass
            time.sleep(0.05)
        assert worker_pid is not None, "worker did not start"
        controller_proc.kill()
        controller_proc.wait(timeout=5)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            proc_stat = Path(f"/proc/{worker_pid}/stat")
            if not proc_stat.exists():
                break
            try:
                state = proc_stat.read_text(encoding="ascii").split()[2]
            except OSError:
                break
            if state == "Z":
                break
            time.sleep(0.05)
        else:
            pytest.fail("candidate remained running after trusted parent died")
