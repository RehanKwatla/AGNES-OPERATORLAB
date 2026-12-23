BASELINE_SOURCE = '''import numpy as np

def prefix_scan(values, _unused=None):
    """Scalar inclusive prefix sum. This is the baseline, not the trusted reference."""
    out = np.empty_like(values)
    acc = values.dtype.type(0)
    for index in range(values.shape[0]):
        acc = acc + values[index]
        out[index] = acc
    return out
'''

ENTRY_POINT = "prefix_scan"
OPERATOR_NAME = "prefix-scan"
