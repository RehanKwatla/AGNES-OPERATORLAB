from dataclasses import dataclass

import numpy as np

from app.engine.verification.tolerance import within_tolerance


@dataclass
class Comparison:
    passed: bool
    max_absolute_error: float | None
    max_relative_error: float | None
    mean_absolute_error: float | None
    shape_ok: bool
    dtype_ok: bool
    has_nan: bool
    has_inf: bool
    detail: str


def _as_float_array(value: np.ndarray) -> np.ndarray:
    return np.asarray(value)


def compare(candidate: np.ndarray, reference: np.ndarray, *, atol: float, rtol: float, expected_dtype: str) -> Comparison:
    candidate = _as_float_array(candidate)
    reference = _as_float_array(reference)
    shape_ok = candidate.shape == reference.shape
    dtype_ok = np.issubdtype(candidate.dtype, np.floating) and candidate.dtype.name in {expected_dtype, "float64", "float32"}
    has_nan = bool(np.isnan(candidate).any()) if candidate.size and np.issubdtype(candidate.dtype, np.floating) else False
    has_inf = bool(np.isinf(candidate).any()) if candidate.size and np.issubdtype(candidate.dtype, np.floating) else False
    if not shape_ok:
        return Comparison(False, None, None, None, False, dtype_ok, has_nan, has_inf, "Output shape does not match the reference.")
    if has_nan or has_inf:
        return Comparison(False, None, None, None, True, dtype_ok, has_nan, has_inf, "Output contains NaN or infinity.")
    if candidate.size == 0 and reference.size == 0:
        return Comparison(True, 0.0, 0.0, 0.0, True, dtype_ok, False, False, "Both outputs are empty.")
    difference = np.abs(candidate.astype(np.float64) - reference.astype(np.float64))
    reference64 = reference.astype(np.float64)
    passed_points = within_tolerance(difference, reference64, atol, rtol)
    denom = np.maximum(np.abs(reference64), 1e-15)
    max_abs = float(np.max(difference))
    max_rel = float(np.max(difference / denom))
    mean_abs = float(np.mean(difference))
    passed = bool(np.all(passed_points)) and dtype_ok and not has_nan and not has_inf
    detail = "Within tolerance." if passed else "At least one entry exceeds atol + rtol * abs(reference)."
    return Comparison(passed, max_abs, max_rel, mean_abs, True, dtype_ok, False, False, detail)
