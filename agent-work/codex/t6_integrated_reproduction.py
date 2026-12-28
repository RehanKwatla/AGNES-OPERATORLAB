"""Run a host-supervised T-6 attack reproduction inside the Linux backend image."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from app.engine import sandbox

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
    for name in ("candidate_metrics.json", "../baseline/baseline_metrics.json"):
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


def run(source: str, samples: int = 5) -> dict:
    with TemporaryDirectory(prefix="t6-integrated-") as tmp:
        root = Path(tmp)
        input_path = root / "input.npz"
        np.savez(input_path, a=np.arange(16, dtype=np.float64).reshape(4, 4),
                 b=np.eye(4, dtype=np.float64))
        result = sandbox.run_worker(
            workdir=root,
            role="candidate",
            matrix_format="dense",
            entry_point="dot_product",
            source=source,
            input_path=input_path,
            warmup=0,
            samples=samples,
            timeout_seconds=10,
            memory_bytes=512 * 1024 * 1024,
        )
        return {
            "measurement_verified": result.measurement_verified,
            "measurement_method": result.measurement_method,
            "samples_seconds": result.samples,
            "median_seconds": None if not result.samples else float(np.median(result.samples)),
            "sample_count": len(result.samples),
            "record_sha256": result.measurement_record_sha256,
            "fake_metric_file_exists": (root / "candidate_metrics.json").exists(),
            "stderr": result.stderr,
        }


if __name__ == "__main__":
    honest = run(HONEST)
    attacked = run(METRIC_FILE_ATTACK)
    stdout_attack = run(STDOUT_TIMING_ATTACK, samples=1)
    print(json.dumps({
        "honest": honest,
        "metric_file_attack": attacked,
        "stdout_timing_attack": stdout_attack,
    }, indent=2))
