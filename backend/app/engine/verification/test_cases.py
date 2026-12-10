from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class MatrixCase:
    name: str
    a_data: np.ndarray
    a_indices: np.ndarray
    a_indptr: np.ndarray
    a_shape: tuple[int, int]
    b_data: np.ndarray
    b_indices: np.ndarray
    b_indptr: np.ndarray
    b_shape: tuple[int, int]
    dtype: str
    kind: str


def _csr_from_dense(dense: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rows, cols = dense.shape
    indptr = [0]
    indices: list[int] = []
    data: list[float] = []
    for row in range(rows):
        nonzero = np.flatnonzero(dense[row])
        indices.extend(int(col) for col in nonzero)
        data.extend(float(dense[row, col]) for col in nonzero)
        indptr.append(len(indices))
    dtype = dense.dtype
    return (
        np.asarray(data, dtype=dtype),
        np.asarray(indices, dtype=np.int32),
        np.asarray(indptr, dtype=np.int32),
    )


def _empty(rows: int, cols: int, dtype: np.dtype) -> tuple[np.ndarray, np.ndarray, np.ndarray, tuple[int, int]]:
    return (
        np.zeros(0, dtype=dtype),
        np.zeros(0, dtype=np.int32),
        np.zeros(rows + 1, dtype=np.int32),
        (rows, cols),
    )


def _random_dense(rng: np.random.Generator, rows: int, cols: int, density: float, dtype: np.dtype, scale: float = 1.0) -> np.ndarray:
    dense = np.zeros((rows, cols), dtype=dtype)
    if rows == 0 or cols == 0 or density <= 0:
        return dense
    nnz = min(cols, max(1, int(round(cols * density))))
    for row in range(rows):
        chosen = rng.choice(cols, size=nnz, replace=False)
        dense[row, chosen] = (rng.standard_normal(nnz) * scale).astype(dtype)
    return dense


def build_sparse_cases(
    *,
    rows: int,
    cols: int,
    inner: int,
    density: float,
    seed: int,
    dtype_name: str,
    include_suite: bool,
) -> list[MatrixCase]:
    dtype = np.dtype(dtype_name)
    rng = np.random.Generator(np.random.PCG64(seed))
    cases: list[MatrixCase] = []

    def add(name: str, left: np.ndarray, right: np.ndarray, kind: str) -> None:
        a_data, a_indices, a_indptr = _csr_from_dense(left)
        b_data, b_indices, b_indptr = _csr_from_dense(right)
        cases.append(
            MatrixCase(
                name=name,
                a_data=a_data,
                a_indices=a_indices,
                a_indptr=a_indptr,
                a_shape=left.shape,
                b_data=b_data,
                b_indices=b_indices,
                b_indptr=b_indptr,
                b_shape=right.shape,
                dtype=dtype_name,
                kind=kind,
            )
        )

    configured_left = _random_dense(rng, rows, inner, density, dtype)
    configured_right = _random_dense(rng, inner, cols, density, dtype)
    add("Configured input", configured_left, configured_right, "configured")
    if not include_suite:
        return cases

    small = np.dtype(dtype_name)
    small_rng = np.random.Generator(np.random.PCG64(seed + 3))
    add("Small matrices", _random_dense(small_rng, 6, 6, 0.4, small), _random_dense(small_rng, 6, 6, 0.4, small), "small")
    large_n = min(rows, 36)
    large_rng = np.random.Generator(np.random.PCG64(seed + 5))
    add(
        "Larger matrices within the limit",
        _random_dense(large_rng, large_n, large_n, 0.15, small),
        _random_dense(large_rng, large_n, large_n, 0.15, small),
        "large",
    )
    empty_left = np.zeros((5, 5), dtype=dtype)
    empty_right = np.zeros((5, 4), dtype=dtype)
    add("Empty sparse matrices", empty_left, empty_right, "empty")
    eye_n = min(8, rows, cols, inner)
    eye = np.eye(eye_n, dtype=dtype)
    add("Identity matrices", eye, eye, "identity")
    sparse_rng = np.random.Generator(np.random.PCG64(seed + 9))
    add(
        "Highly sparse matrices",
        _random_dense(sparse_rng, 12, 12, 0.05, small),
        _random_dense(sparse_rng, 12, 12, 0.05, small),
        "highly_sparse",
    )
    column = np.zeros((8, 8), dtype=dtype)
    column[:, 0] = 1
    row_pattern = np.zeros((8, 8), dtype=dtype)
    row_pattern[0, :] = np.linspace(0.1, 0.8, 8, dtype=dtype)
    add("Column-sparse pattern", column, row_pattern, "pattern")
    other = np.dtype("float32" if dtype_name == "float64" else "float64")
    other_rng = np.random.Generator(np.random.PCG64(seed + 13))
    other_left = _random_dense(other_rng, 5, 5, 0.5, other)
    other_right = _random_dense(other_rng, 5, 5, 0.5, other)
    a_data, a_indices, a_indptr = _csr_from_dense(other_left)
    b_data, b_indices, b_indptr = _csr_from_dense(other_right)
    cases.append(
        MatrixCase(
            name=f"Alternate dtype {other.name}",
            a_data=a_data,
            a_indices=a_indices,
            a_indptr=a_indptr,
            a_shape=other_left.shape,
            b_data=b_data,
            b_indices=b_indices,
            b_indptr=b_indptr,
            b_shape=other_right.shape,
            dtype=other.name,
            kind="dtype",
        )
    )
    edge_rng = np.random.Generator(np.random.PCG64(seed + 17))
    add(
        "Near-zero values",
        _random_dense(edge_rng, 5, 5, 0.6, small, scale=1e-8),
        _random_dense(edge_rng, 5, 5, 0.6, small, scale=1e-8),
        "edge",
    )
    add(
        "Large magnitude values",
        _random_dense(edge_rng, 4, 4, 0.5, small, scale=1e6),
        _random_dense(edge_rng, 4, 4, 0.5, small, scale=1e3),
        "edge",
    )
    return cases


def build_dense_case(*, rows: int, cols: int, inner: int, seed: int, dtype_name: str) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.Generator(np.random.PCG64(seed))
    dtype = np.dtype(dtype_name)
    left = rng.standard_normal((rows, inner)).astype(dtype)
    right = rng.standard_normal((inner, cols)).astype(dtype)
    return left, right
