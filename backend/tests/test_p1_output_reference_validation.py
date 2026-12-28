from types import SimpleNamespace

import numpy as np
import pytest

from app.engine.runner import _load_output, _output_contract
from app.engine.verification.comparator import compare


def test_correct_empty_output_passes_only_with_expected_dtype_and_shape():
    actual = compare(
        np.empty((0, 3), dtype=np.float32),
        np.empty((0, 3), dtype=np.float32),
        atol=0.0,
        rtol=0.0,
        expected_dtype="float32",
        expected_shape=(0, 3),
    )
    assert actual.passed
    assert actual.dtype_ok and actual.shape_ok


def test_wrong_dtype_empty_candidate_is_rejected():
    actual = compare(
        np.empty((0,), dtype=np.float32), np.empty((0,), dtype=np.float64),
        atol=0.0, rtol=0.0, expected_dtype="float64",
    )
    assert not actual.passed
    assert not actual.dtype_ok
    assert "dtype" in actual.detail


def test_wrong_dtype_nonempty_candidate_is_rejected():
    actual = compare(
        np.array([1], dtype=np.int64), np.array([1], dtype=np.float64),
        atol=0.0, rtol=0.0, expected_dtype="float64",
    )
    assert not actual.passed
    assert not actual.dtype_ok


def test_unexpected_object_dtype_is_rejected_without_coercion():
    reference = np.array([1.0], dtype=np.float64)
    candidate = np.array([object()], dtype=object)
    actual = compare(candidate, reference, atol=0.0, rtol=0.0, expected_dtype="float64")
    assert not actual.passed
    assert not actual.dtype_ok


def test_output_shape_contract_rejects_matching_but_wrong_shapes():
    actual = compare(
        np.empty((0,), dtype=np.float64), np.empty((0,), dtype=np.float64),
        atol=0.0, rtol=0.0, expected_dtype="float64", expected_shape=(2, 0),
    )
    assert not actual.passed
    assert not actual.shape_ok


def test_malformed_worker_output_is_rejected():
    result = SimpleNamespace(output_bytes=b"not a numpy file", returncode=0, timed_out=False)
    assert _load_output(result) is None


def test_reference_output_contract_keeps_operator_specific_shapes_and_fft_dtype(tmp_path):
    path = tmp_path / "fft.npz"
    np.savez(path, a=np.ones(5, dtype=np.float32), b=np.array(0, dtype=np.float32))
    assert _output_contract("fft", path) == ("complex128", (5,))


@pytest.mark.parametrize("invalid", [np.nan, np.inf, -np.inf], ids=["nan", "positive-inf", "negative-inf"])
def test_matching_invalid_reference_and_candidate_never_pass(invalid):
    reference = np.array([invalid], dtype=np.float64)
    candidate = reference.copy()
    actual = compare(candidate, reference, atol=100.0, rtol=100.0, expected_dtype="float64")
    assert not actual.passed
    assert actual.reference_has_nan == bool(np.isnan(invalid))
    assert actual.reference_has_inf == bool(np.isinf(invalid))


@pytest.mark.parametrize("invalid", [np.nan, np.inf, -np.inf], ids=["nan", "positive-inf", "negative-inf"])
def test_invalid_candidate_is_rejected(invalid):
    reference = np.array([1.0], dtype=np.float64)
    candidate = np.array([invalid], dtype=np.float64)
    actual = compare(candidate, reference, atol=100.0, rtol=100.0, expected_dtype="float64")
    assert not actual.passed
    assert actual.has_nan == bool(np.isnan(invalid))
    assert actual.has_inf == bool(np.isinf(invalid))
    assert not actual.reference_has_nan
    assert not actual.reference_has_inf


@pytest.mark.parametrize("invalid", [np.nan, np.inf, -np.inf], ids=["nan", "positive-inf", "negative-inf"])
def test_invalid_reference_is_rejected_even_for_finite_candidate(invalid):
    reference = np.array([invalid], dtype=np.float64)
    candidate = np.array([1.0], dtype=np.float64)
    actual = compare(candidate, reference, atol=100.0, rtol=100.0, expected_dtype="float64")
    assert not actual.passed
    assert "Reference output" in actual.detail

