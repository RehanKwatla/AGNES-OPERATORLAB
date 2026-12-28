import numpy as np
import pytest

from app.engine.operators.fir_convolution import BASELINE_SOURCE, ENTRY_POINT
from app.engine.runner import run_operator


def _load_baseline():
    ns: dict = {}
    exec(BASELINE_SOURCE, ns)  # noqa: S102 - loading trusted in-repo baseline for unit testing
    return ns[ENTRY_POINT]


@pytest.mark.parametrize("k", [3, 4, 5, 6, 8])
@pytest.mark.parametrize("n", [1, 2, 4, 6, 8, 16, 33])
def test_fir_baseline_matches_numpy_convolve_same_for_odd_and_even_kernels(n, k):
    fir_convolution = _load_baseline()
    rng = np.random.Generator(np.random.PCG64(1000 + n * 31 + k))
    signal = rng.standard_normal(n)
    kernel = rng.standard_normal(k)

    expected = np.convolve(signal, kernel, mode="same")
    actual = fir_convolution(signal, kernel)

    assert actual.shape == expected.shape
    assert actual.shape == (max(n, k),)
    np.testing.assert_allclose(actual, expected, rtol=1e-12, atol=1e-12)


@pytest.mark.parametrize(
    "kernel",
    [
        np.array([1.0, 2.0, 3.0]),
        np.array([1.0, -2.0, 0.5, 4.0]),
        np.array([0.2, -0.5, 1.5, -0.1, 0.8]),
        np.array([1.0, 0.0, 0.0, 0.0, 0.0, -1.0]),
        np.array([3.0, -1.0, 2.0, 0.5, -0.5, 1.25, -2.5, 0.75]),
    ],
)
def test_fir_asymmetric_kernels_and_impulse_boundary(kernel):
    fir_convolution = _load_baseline()
    n = 12
    # Impulse at index 0 tests left boundary alignment; impulse at n-1 tests right boundary alignment.
    for pos in (0, n // 2, n - 1):
        signal = np.zeros(n, dtype=np.float64)
        signal[pos] = 1.0
        expected = np.convolve(signal, kernel, mode="same")
        actual = fir_convolution(signal, kernel)
        assert actual.shape == expected.shape
        np.testing.assert_allclose(actual, expected, rtol=1e-12, atol=1e-12)


def test_fir_float32_tolerance_and_dtype():
    fir_convolution = _load_baseline()
    rng = np.random.Generator(np.random.PCG64(7))
    for k in (3, 4, 5, 6, 8):
        signal = rng.standard_normal(15).astype(np.float32)
        kernel = rng.standard_normal(k).astype(np.float32)
        expected = np.convolve(signal, kernel, mode="same")
        actual = fir_convolution(signal, kernel)
        assert actual.shape == expected.shape
        assert actual.dtype == expected.dtype
        np.testing.assert_allclose(actual, expected, rtol=1e-5, atol=1e-5)


@pytest.mark.parametrize("rows", [1, 2, 4, 6, 8, 9, 32])
def test_fir_runner_sandbox_passes_for_even_and_odd_sizes(rows):
    candidate = "import numpy as np\ndef fir_convolution(signal, kernel):\n    return np.asarray(np.convolve(signal, kernel, mode='same'))\n"
    report = run_operator(
        "fir-convolution",
        rows=rows,
        cols=rows,
        inner=rows,
        density=0.25,
        seed=42,
        dtype="float64",
        atol=1e-8,
        rtol=0.0,
        candidate_source=candidate,
        warmup=0,
        samples=1,
    )
    assert report.execution_status == "succeeded"
    assert report.verification_status == "pass"
