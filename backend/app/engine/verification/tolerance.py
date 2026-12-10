import numpy as np


def within_tolerance(absolute_error: np.ndarray, reference: np.ndarray, atol: float, rtol: float) -> np.ndarray:
    """Pointwise rule: abs(candidate - reference) <= atol + rtol * abs(reference)."""
    return absolute_error <= (atol + rtol * np.abs(reference))
