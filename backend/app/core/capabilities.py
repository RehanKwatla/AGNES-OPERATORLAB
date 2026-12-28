from dataclasses import dataclass


@dataclass(frozen=True)
class OperatorCapability:
    code: str
    name: str
    entry_point: str
    expected_args: int
    executable: bool
    candidate_generation_supported: bool
    requires_density: bool
    reference_description: str
    supported_strategies: tuple[str, ...]
    default_rows: int
    default_cols: int
    default_inner: int


OPERATOR_CAPABILITIES: dict[str, OperatorCapability] = {
    "sparse-gemm": OperatorCapability(
        code="sparse-gemm",
        name="Sparse GEMM",
        entry_point="sparse_gemm",
        expected_args=2,
        executable=True,
        candidate_generation_supported=True,
        requires_density=True,
        reference_description="scipy.sparse.csr_matrix multiplication (A @ B)",
        supported_strategies=(
            "csr_direct_dispatch",
            "csr_traversal_opt",
            "loop_restructuring",
            "memory_locality_blocking",
            "reduced_allocations",
            "vectorized_accumulation",
            "hybrid_or_custom",
        ),
        default_rows=64,
        default_cols=64,
        default_inner=64,
    ),
    "dot-product": OperatorCapability(
        code="dot-product",
        name="Dot product",
        entry_point="dot_product",
        expected_args=2,
        executable=True,
        candidate_generation_supported=True,
        requires_density=False,
        reference_description="numpy.dot(a, b)",
        supported_strategies=(
            "dot_numpy_blas",
            "dot_vectorized_sum",
            "dot_scalar_loop",
            "dot_builtin_sum",
            "dot_compensated_or_blocked",
            "hybrid_or_custom",
        ),
        default_rows=256,
        default_cols=1,
        default_inner=1,
    ),
    "blocked-gemm": OperatorCapability(
        code="blocked-gemm",
        name="Blocked GEMM",
        entry_point="dense_gemm",
        expected_args=2,
        executable=True,
        candidate_generation_supported=True,
        requires_density=False,
        reference_description="numpy.matmul(A, B)",
        supported_strategies=(
            "gemm_blas_dispatch",
            "gemm_ikj_loop",
            "gemm_blocked_tiling",
            "gemm_memory_locality",
            "gemm_reduced_allocations",
            "gemm_hybrid_or_custom",
        ),
        default_rows=64,
        default_cols=64,
        default_inner=64,
    ),
    "tree-reduction": OperatorCapability(
        code="tree-reduction",
        name="Tree reduction",
        entry_point="tree_reduction",
        expected_args=2,
        executable=True,
        candidate_generation_supported=True,
        requires_density=False,
        reference_description="numpy.sum(values)",
        supported_strategies=(
            "reduction_numpy_sum",
            "reduction_pairwise_tree",
            "reduction_compensated",
            "reduction_scalar_loop",
            "hybrid_or_custom",
        ),
        default_rows=256,
        default_cols=1,
        default_inner=1,
    ),
    "prefix-scan": OperatorCapability(
        code="prefix-scan",
        name="Prefix scan",
        entry_point="prefix_scan",
        expected_args=2,
        executable=True,
        candidate_generation_supported=True,
        requires_density=False,
        reference_description="numpy.cumsum(values)",
        supported_strategies=(
            "scan_numpy_cumsum",
            "scan_blocked",
            "scan_scalar_loop",
            "hybrid_or_custom",
        ),
        default_rows=256,
        default_cols=1,
        default_inner=1,
    ),
    "fir-convolution": OperatorCapability(
        code="fir-convolution",
        name="FIR convolution",
        entry_point="fir_convolution",
        expected_args=2,
        executable=True,
        candidate_generation_supported=True,
        requires_density=False,
        reference_description="numpy.convolve(signal, kernel, mode='same')",
        supported_strategies=(
            "fir_numpy_convolve",
            "fir_fft_overlap",
            "fir_vectorized_window",
            "fir_scalar_loop",
            "hybrid_or_custom",
        ),
        default_rows=256,
        default_cols=1,
        default_inner=1,
    ),
    "finite-difference": OperatorCapability(
        code="finite-difference",
        name="Finite difference",
        entry_point="finite_difference",
        expected_args=2,
        executable=True,
        candidate_generation_supported=True,
        requires_density=False,
        reference_description="1D central finite difference",
        supported_strategies=(
            "fd_vectorized_slice",
            "fd_preallocated",
            "fd_scalar_loop",
            "hybrid_or_custom",
        ),
        default_rows=256,
        default_cols=1,
        default_inner=1,
    ),
    "layer-normalization": OperatorCapability(
        code="layer-normalization",
        name="Layer normalization",
        entry_point="layer_norm",
        expected_args=2,
        executable=True,
        candidate_generation_supported=True,
        requires_density=False,
        reference_description="numpy mean and population variance, epsilon 1e-5",
        supported_strategies=(
            "ln_vectorized_numpy",
            "ln_centered_two_pass",
            "ln_welford_online",
            "ln_fused_single_pass",
            "ln_float64_accumulation",
            "ln_scalar_loops",
            "hybrid_or_custom",
        ),
        default_rows=256,
        default_cols=1,
        default_inner=1,
    ),
}


def get_capability(code: str) -> OperatorCapability:
    try:
        return OPERATOR_CAPABILITIES[code]
    except KeyError as exc:
        known = ", ".join(sorted(OPERATOR_CAPABILITIES))
        raise KeyError(f"Unknown operator capability {code!r}. Known: {known}.") from exc


def generation_supported_operators() -> set[str]:
    return {code for code, cap in OPERATOR_CAPABILITIES.items() if cap.candidate_generation_supported}
