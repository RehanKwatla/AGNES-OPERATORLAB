BASELINE_SOURCE = '''import numpy as np

def dot_product(a, b):
    """Scalar loop. This is the baseline, not the trusted reference."""
    total = a.dtype.type(0)
    for index in range(a.shape[0]):
        total = total + a[index] * b[index]
    return np.asarray(total)
'''

ENTRY_POINT = "dot_product"
OPERATOR_NAME = "dot-product"
