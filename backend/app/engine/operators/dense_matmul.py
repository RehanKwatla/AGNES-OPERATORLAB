BASELINE_SOURCE = '''import numpy as np

def dense_gemm(A, B):
    """Triple-loop dense product. This is the baseline, not the trusted reference."""
    rows, shared = A.shape
    cols = B.shape[1]
    product = np.zeros((rows, cols), dtype=np.result_type(A.dtype, B.dtype))
    for i in range(rows):
        for p in range(shared):
            product[i, :] += A[i, p] * B[p, :]
    return product
'''

ENTRY_POINT = "dense_gemm"
OPERATOR_NAME = "dense-matmul"
