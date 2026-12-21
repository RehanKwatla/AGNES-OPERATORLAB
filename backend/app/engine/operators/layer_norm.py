"""Layer normalization over one vector.

Epsilon is 1e-5 and is passed in as the second argument. Variance is the
population variance (divide by n). The trusted reference is the same formula
with NumPy reductions, copied into the worker harness so the child process
does not import this package.
"""

EPS = 1e-5

BASELINE_SOURCE = '''import numpy as np

def layer_norm(x, eps):
    """Two Python loops. This is the baseline, not the trusted reference."""
    count = x.shape[0]
    total = x.dtype.type(0)
    for index in range(count):
        total = total + x[index]
    mean = total / count
    squared = x.dtype.type(0)
    for index in range(count):
        delta = x[index] - mean
        squared = squared + delta * delta
    variance = squared / count
    scale = np.sqrt(variance + eps)
    output = np.empty_like(x)
    for index in range(count):
        output[index] = (x[index] - mean) / scale
    return output
'''

ENTRY_POINT = "layer_norm"
OPERATOR_NAME = "layer-normalization"
