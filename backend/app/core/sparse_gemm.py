"""Audited CSR SpGEMM kernels.

The baseline and the candidate are different implementations. The NumPy
product of the dense forms is the oracle and is not used as either timed kernel.
"""

from dataclasses import dataclass

import numpy as np
from scipy import sparse


@dataclass(frozen=True)
class CSR:
    indptr: np.ndarray
    indices: np.ndarray
    data: np.ndarray
    shape: tuple[int, int]

    def dense(self) -> np.ndarray:
        out = np.zeros(self.shape, dtype=np.float64)
        for row in range(self.shape[0]):
            start = int(self.indptr[row])
            end = int(self.indptr[row + 1])
            out[row, self.indices[start:end]] = self.data[start:end]
        return out


def generator(seed: int) -> np.random.Generator:
    return np.random.Generator(np.random.PCG64(int(seed)))


def random_csr(rng: np.random.Generator, rows: int, cols: int, density: float) -> CSR:
    nnz = 0 if density <= 0 else min(cols, max(1, int(round(cols * density))))
    indptr = [0]
    indices: list[int] = []
    data: list[float] = []
    for _ in range(rows):
        if nnz == 0:
            indptr.append(len(indices))
            continue
        chosen = np.sort(rng.choice(cols, size=nnz, replace=False))
        values = rng.standard_normal(nnz)
        indices.extend(int(col) for col in chosen)
        data.extend(float(value) for value in values)
        indptr.append(len(indices))
    return CSR(
        np.asarray(indptr, dtype=np.int32),
        np.asarray(indices, dtype=np.int32),
        np.asarray(data, dtype=np.float64),
        (rows, cols),
    )


def diagonal_csr(rng: np.random.Generator, rows: int, cols: int) -> CSR:
    count = min(rows, cols)
    indptr = np.zeros(rows + 1, dtype=np.int32)
    indices = np.arange(count, dtype=np.int32)
    data = rng.standard_normal(count).astype(np.float64)
    for row in range(rows):
        indptr[row + 1] = min(row + 1, count)
    return CSR(indptr, indices, data, (rows, cols))


def single_nonzero_csr(rng: np.random.Generator, rows: int, cols: int) -> CSR:
    indptr = np.zeros(rows + 1, dtype=np.int32)
    indptr[1:] = 1
    indices = np.zeros(1, dtype=np.int32)
    data = np.asarray([float(rng.standard_normal())], dtype=np.float64)
    return CSR(indptr, indices, data, (rows, cols))


def scale_csr(matrix: CSR, factor: float) -> CSR:
    return CSR(matrix.indptr, matrix.indices, matrix.data * factor, matrix.shape)


def naive_spgemm(left: CSR, right: CSR) -> np.ndarray:
    """Gustavson row accumulation over CSR arrays. This is the timed baseline."""
    rows, shared = left.shape
    shared_right, cols = right.shape
    if shared != shared_right:
        raise ValueError("CSR inner dimensions do not match.")
    right_rows: list[tuple[np.ndarray, np.ndarray]] = []
    for row in range(shared):
        start = int(right.indptr[row])
        end = int(right.indptr[row + 1])
        right_rows.append((right.indices[start:end], right.data[start:end]))
    product = np.zeros((rows, cols), dtype=np.float64)
    for row in range(rows):
        start = int(left.indptr[row])
        end = int(left.indptr[row + 1])
        for cursor in range(start, end):
            column = int(left.indices[cursor])
            value = float(left.data[cursor])
            right_index, right_values = right_rows[column]
            product[row, right_index] += value * right_values
    return product


def scipy_spgemm(left: CSR, right: CSR) -> np.ndarray:
    """SciPy CSR matmul. This is the timed candidate."""
    left_matrix = sparse.csr_matrix((left.data, left.indices, left.indptr), shape=left.shape)
    right_matrix = sparse.csr_matrix((right.data, right.indices, right.indptr), shape=right.shape)
    return (left_matrix @ right_matrix).toarray()


def numpy_oracle(left: CSR, right: CSR) -> np.ndarray:
    """Dense NumPy product. Independent of both timed kernels."""
    return left.dense() @ right.dense()
