import time
import tracemalloc
from dataclasses import dataclass

import numpy as np

from app.core.sparse_gemm import (
    CSR,
    diagonal_csr,
    naive_spgemm,
    numpy_oracle,
    random_csr,
    scale_csr,
    scipy_spgemm,
    single_nonzero_csr,
    generator,
)

TIME_BUDGET_SECONDS = 30.0
SAMPLE_COUNT = 5
BASELINE_KERNEL = "naive_csr_spgemm"
CANDIDATE_KERNEL = "scipy_csr_spgemm"


class TimeBudgetExceeded(Exception):
    pass


@dataclass
class KernelTiming:
    kernel_id: str
    sample_seconds: list[float]
    min_seconds: float
    median_seconds: float
    peak_tracemalloc_bytes: int


@dataclass
class CaseResult:
    name: str
    shape: str
    abs_error: float
    rel_error: float
    atol: float
    result: str


@dataclass
class ExecutionOutcome:
    baseline: KernelTiming
    candidate: KernelTiming
    cases: list[CaseResult]
    verification_status: str
    max_abs_error: float
    max_rel_error: float
    atol: float
    speedup: float | None


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _errors(actual: np.ndarray, expected: np.ndarray) -> tuple[float, float]:
    difference = np.abs(actual - expected)
    if difference.size == 0:
        return 0.0, 0.0
    absolute = float(np.max(difference))
    relative = float(np.max(difference / np.maximum(np.abs(expected), 1e-15)))
    return absolute, relative


def _measure(function, samples: int = SAMPLE_COUNT) -> tuple[list[float], int, np.ndarray]:
    warmup_started = time.perf_counter()
    function()
    if time.perf_counter() - warmup_started > TIME_BUDGET_SECONDS:
        raise TimeBudgetExceeded()
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        taken: list[float] = []
        result: np.ndarray | None = None
        for _ in range(samples):
            started = time.perf_counter()
            result = function()
            elapsed = time.perf_counter() - started
            if elapsed > TIME_BUDGET_SECONDS:
                raise TimeBudgetExceeded()
            taken.append(float(elapsed))
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if result is None:
        raise RuntimeError("Kernel produced no output.")
    return taken, int(peak), result


def _timing(kernel_id: str, samples: list[float], peak: int) -> KernelTiming:
    return KernelTiming(
        kernel_id=kernel_id,
        sample_seconds=samples,
        min_seconds=min(samples),
        median_seconds=_median(samples),
        peak_tracemalloc_bytes=peak,
    )


def _case(name: str, rows: int, inner: int, cols: int, actual: np.ndarray, expected: np.ndarray, atol: float) -> CaseResult:
    absolute, relative = _errors(actual, expected)
    return CaseResult(
        name=name,
        shape=f"{rows}x{inner}x{cols}",
        abs_error=absolute,
        rel_error=relative,
        atol=atol,
        result="pass" if absolute <= atol else "fail",
    )


def execute_sparse_gemm(
    *,
    rows: int,
    cols: int,
    inner: int,
    density: float,
    seed: int,
    atol: float,
) -> ExecutionOutcome:
    rng = generator(seed)
    left = random_csr(rng, rows, inner, density)
    right = random_csr(rng, inner, cols, density)

    baseline_samples, baseline_peak, baseline_product = _measure(lambda: naive_spgemm(left, right))
    candidate_samples, candidate_peak, candidate_product = _measure(lambda: scipy_spgemm(left, right))
    reference = numpy_oracle(left, right)

    cases = [
        _case("Configured random", rows, inner, cols, candidate_product, reference, atol),
        _case("Baseline agrees with NumPy oracle", rows, inner, cols, baseline_product, reference, atol),
    ]
    cases.extend(
        _extra_cases(rows=rows, cols=cols, inner=inner, density=density, seed=seed, atol=atol)
    )
    status = "pass" if all(case.result == "pass" for case in cases) else "fail"
    absolute_values = [case.abs_error for case in cases]
    relative_values = [case.rel_error for case in cases]
    baseline = _timing(BASELINE_KERNEL, baseline_samples, baseline_peak)
    candidate = _timing(CANDIDATE_KERNEL, candidate_samples, candidate_peak)
    speedup = None
    if status == "pass" and candidate.median_seconds > 0:
        speedup = baseline.median_seconds / candidate.median_seconds
    return ExecutionOutcome(
        baseline=baseline,
        candidate=candidate,
        cases=cases,
        verification_status=status,
        max_abs_error=max(absolute_values),
        max_rel_error=max(relative_values),
        atol=atol,
        speedup=speedup,
    )


def _extra_cases(*, rows: int, cols: int, inner: int, density: float, seed: int, atol: float) -> list[CaseResult]:
    sparse_density = min(density, 0.01)
    draws: list[tuple[str, CSR, CSR]] = []
    diagonal_rng = generator(seed + 11)
    draws.append(("Diagonal pattern", diagonal_csr(diagonal_rng, rows, inner), random_csr(diagonal_rng, inner, cols, density)))
    sparse_rng = generator(seed + 17)
    draws.append(("Sparser draw", random_csr(sparse_rng, rows, inner, sparse_density), random_csr(sparse_rng, inner, cols, sparse_density)))
    single_rng = generator(seed + 23)
    draws.append(("Single nonzero", single_nonzero_csr(single_rng, rows, inner), single_nonzero_csr(single_rng, inner, cols)))
    scaled_rng = generator(seed + 29)
    draws.append(
        (
            "Near-zero scale",
            scale_csr(random_csr(scaled_rng, rows, inner, density), 1e-8),
            scale_csr(random_csr(scaled_rng, inner, cols, density), 1e-8),
        )
    )
    results: list[CaseResult] = []
    for name, left, right in draws:
        actual = scipy_spgemm(left, right)
        expected = numpy_oracle(left, right)
        results.append(_case(name, rows, inner, cols, actual, expected, atol))
    return results
