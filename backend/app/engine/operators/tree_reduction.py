BASELINE_SOURCE = '''import numpy as np

def tree_reduction(values, _unused=None):
    """Scalar loop sum reduction. This is the baseline, not the trusted reference."""
    total = values.dtype.type(0)
    for index in range(values.shape[0]):
        total = total + values[index]
    return np.asarray(total)
'''

ENTRY_POINT = "tree_reduction"
OPERATOR_NAME = "tree-reduction"
