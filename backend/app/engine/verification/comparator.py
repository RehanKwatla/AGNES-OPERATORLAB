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
    reference_has_nan: bool = False
    reference_has_inf: bool = False


def _flags(value: np.ndarray) -> tuple[bool, bool]:
    if value.dtype.kind not in "fc":
        return False, False
    return bool(np.isnan(value).any()), bool(np.isinf(value).any())


def compare(
    candidate: np.ndarray,
    reference: np.ndarray,
    *,
    atol: float,
    rtol: float,
    expected_dtype: str,
    expected_shape: tuple[int, ...] | None = None,
) -> Comparison:
    candidate = np.asarray(candidate)
    reference = np.asarray(reference)

    try:
        contract_dtype = np.dtype(expected_dtype)
        contract_dtype_ok = contract_dtype.kind in "fc"
    except (TypeError, ValueError):
        contract_dtype = None
        contract_dtype_ok = False

    candidate_nan, candidate_inf = _flags(candidate)
    reference_nan, reference_inf = _flags(reference)
    shape_ok = candidate.shape == reference.shape and (
        expected_shape is None
        or (candidate.shape == expected_shape and reference.shape == expected_shape)
    )
    dtype_ok = (
        contract_dtype_ok
        and candidate.dtype == contract_dtype
        and reference.dtype == contract_dtype
    )

    # Reference validity is independent of candidate equality. Matching NaNs
    # or infinities can never establish correctness against a broken oracle.
    if reference_nan or reference_inf:
        return Comparison(
            False, None, None, None, shape_ok, dtype_ok, candidate_nan,
            candidate_inf, "Reference output contains NaN or infinity.",
            reference_nan, reference_inf,
        )
    if candidate_nan or candidate_inf:
        return Comparison(
            False, None, None, None, shape_ok, dtype_ok, candidate_nan,
            candidate_inf, "Candidate output contains NaN or infinity.",
            reference_nan, reference_inf,
        )
    if not contract_dtype_ok:
        return Comparison(
            False, None, None, None, shape_ok, False, candidate_nan,
            candidate_inf, "Expected output dtype is unsupported.",
            reference_nan, reference_inf,
        )
    if reference.dtype != contract_dtype:
        return Comparison(
            False, None, None, None, shape_ok, False, candidate_nan,
            candidate_inf,
            f"Reference dtype {reference.dtype} does not match the {contract_dtype} output contract.",
            reference_nan, reference_inf,
        )
    if not shape_ok:
        return Comparison(
            False, None, None, None, False, dtype_ok, candidate_nan,
            candidate_inf, "Output shape does not match the operator contract.",
            reference_nan, reference_inf,
        )
    if candidate.dtype != contract_dtype:
        return Comparison(
            False, None, None, None, True, False, candidate_nan,
            candidate_inf,
            f"Candidate dtype {candidate.dtype} does not match the {contract_dtype} output contract.",
            reference_nan, reference_inf,
        )
    if candidate.size == 0:
        return Comparison(
            True, 0.0, 0.0, 0.0, True, True, False, False,
            "Both outputs are empty and satisfy the operator contract.",
            reference_nan, reference_inf,
        )

    if contract_dtype.kind == "c":
        candidate_values = candidate.astype(np.complex128, copy=False)
        reference_values = reference.astype(np.complex128, copy=False)
        difference = np.abs(candidate_values - reference_values)
        reference_mag = np.abs(reference_values)
    else:
        candidate_values = candidate.astype(np.float64, copy=False)
        reference_values = reference.astype(np.float64, copy=False)
        difference = np.abs(candidate_values - reference_values)
        reference_mag = np.abs(reference_values)
    passed_points = within_tolerance(difference, reference_mag, atol, rtol)
    denom = np.maximum(reference_mag, 1e-15)
    max_abs = float(np.max(difference))
    max_rel = float(np.max(difference / denom))
    mean_abs = float(np.mean(difference))
    passed = bool(np.all(passed_points))
    detail = "Within tolerance." if passed else "At least one entry exceeds atol + rtol * abs(reference)."
    return Comparison(
        passed, max_abs, max_rel, mean_abs, True, True, False, False, detail,
        reference_nan, reference_inf,
    )
