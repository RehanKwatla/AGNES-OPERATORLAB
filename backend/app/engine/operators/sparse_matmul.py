BASELINE_SOURCE = '''import numpy as np

def sparse_gemm(A, B):
    """Row-wise CSR accumulation. This is the baseline, not the trusted reference."""
    left = A.tocsr()
    right = B.tocsr()
    rows, _shared = left.shape
    cols = right.shape[1]
    out_dtype = np.result_type(left.dtype, right.dtype)
    product = np.zeros((rows, cols), dtype=out_dtype)
    for row in range(rows):
        start = int(left.indptr[row])
        end = int(left.indptr[row + 1])
        for cursor in range(start, end):
            column = int(left.indices[cursor])
            product[row, :] += left.data[cursor] * np.asarray(right.getrow(column).todense()).reshape(-1)
    return product
'''

REFERENCE_NOTE = "Trusted reference is SciPy CSR matrix multiplication, executed in a separate worker from the candidate."
ENTRY_POINT = "sparse_gemm"
OPERATOR_NAME = "sparse-matmul"
