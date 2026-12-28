import ast
from typing import Literal

from pydantic import BaseModel

StrategyCategory = Literal[
    "csr_direct_dispatch",
    "csr_traversal_opt",
    "loop_restructuring",
    "memory_locality_blocking",
    "reduced_allocations",
    "vectorized_accumulation",
    "dot_numpy_blas",
    "dot_vectorized_sum",
    "dot_scalar_loop",
    "dot_builtin_sum",
    "dot_compensated_or_blocked",
    "ln_vectorized_numpy",
    "ln_centered_two_pass",
    "ln_welford_online",
    "ln_fused_single_pass",
    "ln_float64_accumulation",
    "ln_scalar_loops",
    "gemm_blas_dispatch",
    "gemm_ikj_loop",
    "gemm_blocked_tiling",
    "gemm_memory_locality",
    "gemm_reduced_allocations",
    "gemm_hybrid_or_custom",
    "reduction_numpy_sum",
    "reduction_pairwise_tree",
    "reduction_compensated",
    "reduction_scalar_loop",
    "scan_numpy_cumsum",
    "scan_blocked",
    "scan_scalar_loop",
    "fir_numpy_convolve",
    "fir_fft_overlap",
    "fir_vectorized_window",
    "fir_scalar_loop",
    "fd_vectorized_slice",
    "fd_preallocated",
    "fd_scalar_loop",
    "hybrid_or_custom",
]

STRATEGY_TAXONOMY: dict[StrategyCategory, dict[str, str]] = {
    "csr_direct_dispatch": {
        "name": "Direct Compiled CSR Dispatch",
        "description": "Delegates Sparse GEMM directly to compiled SciPy/NumPy routines (`A @ B` or `A.dot(B)`).",
        "trade_offs": "Low Python overhead and strong baseline speed; limited custom fusion inside Python.",
    },
    "csr_traversal_opt": {
        "name": "Explicit CSR Pointer Traversal",
        "description": "Traverses CSR `indptr`, `indices`, and `data` arrays directly to skip structural zeros.",
        "trade_offs": "Zero-skipping is algorithmic, but Python inner loops incur interpreter overhead.",
    },
    "loop_restructuring": {
        "name": "Loop Restructuring",
        "description": "Uses nested explicit loops with restructured iteration order (e.g., i-k-j row access).",
        "trade_offs": "Improves cache locality conceptually, though pure Python loop overhead can dominate.",
    },
    "memory_locality_blocking": {
        "name": "Cache / Row Blocking",
        "description": "Partitions matrix rows or columns into fixed-size blocks/tiles.",
        "trade_offs": "Improves temporal locality on larger workloads; extra loop bookkeeping on small matrices.",
    },
    "reduced_allocations": {
        "name": "Reduced Intermediate Allocations",
        "description": "Avoids dense materialization or preallocates sparse/output buffers once before accumulation.",
        "trade_offs": "Lower peak memory pressure; requires careful index/buffer management.",
    },
    "vectorized_accumulation": {
        "name": "Vectorized NumPy Accumulation",
        "description": "Uses vectorized NumPy operations (e.g., `np.add.at`, `np.bincount`, slice scaling).",
        "trade_offs": "Faster than scalar Python loops; temporary arrays can increase memory footprint.",
    },
    "dot_numpy_blas": {
        "name": "Compiled BLAS Dot Product",
        "description": "Delegates dot product directly to `np.dot`, `a @ b`, `np.inner`, or `np.vdot`.",
        "trade_offs": "Very low overhead and SIMD/BLAS acceleration; minimal custom fusion flexibility.",
    },
    "dot_vectorized_sum": {
        "name": "Vectorized Elementwise Sum / Einsum",
        "description": "Computes dot product using `np.sum(a * b)` or `np.einsum`.",
        "trade_offs": "Concise vectorized code; `a * b` may allocate a temporary array of length n.",
    },
    "dot_scalar_loop": {
        "name": "Scalar Python Loop Accumulation",
        "description": "Iterates element-by-element in a Python loop to accumulate products.",
        "trade_offs": "Transparent and zero temp arrays, but typically slower due to interpreter overhead.",
    },
    "dot_builtin_sum": {
        "name": "Built-in Python sum() Reduction",
        "description": "Uses Python's built-in `sum(...)` over elementwise products or `zip`/`map`.",
        "trade_offs": "Avoids explicit loop mutation; still slower than compiled NumPy BLAS on large vectors.",
    },
    "dot_compensated_or_blocked": {
        "name": "Compensated / Chunked Accumulation",
        "description": "Uses chunked/blocked slicing or Kahan-style compensation for numerical stability or locality.",
        "trade_offs": "Improves accuracy or cache behavior at the cost of extra instructions.",
    },
    "ln_vectorized_numpy": {
        "name": "Vectorized NumPy Mean/Variance",
        "description": "Uses compiled NumPy reductions (`np.mean`, `np.var(ddof=0)`, `np.std`).",
        "trade_offs": "Concise and fast; creates temporary arrays for centering and scaling.",
    },
    "ln_centered_two_pass": {
        "name": "Centered Two-Pass Variance",
        "description": "Computes mean first, shifts `x - mean`, then accumulates population variance.",
        "trade_offs": "Strong numerical stability with moderate memory bandwidth cost (two passes).",
    },
    "ln_welford_online": {
        "name": "Welford Online Variance",
        "description": "Computes mean and variance in a single streaming update pass (Welford algorithm).",
        "trade_offs": "High numerical stability in one pass; slow in pure Python loops.",
    },
    "ln_fused_single_pass": {
        "name": "Fused Single-Pass Normalization",
        "description": "Combines mean, variance, and inverse-std scaling with minimized passes or E[x^2] - E[x]^2.",
        "trade_offs": "Fewer memory passes; naive E[x^2] - E[x]^2 risks catastrophic cancellation.",
    },
    "ln_float64_accumulation": {
        "name": "Float64 Precision Accumulation",
        "description": "Promotes intermediate mean/variance reductions to float64 before casting back.",
        "trade_offs": "Improved numerical precision on float32 inputs with slightly higher memory bandwidth.",
    },
    "ln_scalar_loops": {
        "name": "Scalar Python Loop Normalization",
        "description": "Explicit Python loops computing mean, variance, and normalized output.",
        "trade_offs": "Zero NumPy temp arrays, but high Python interpreter overhead.",
    },
    "gemm_blas_dispatch": {
        "name": "Compiled BLAS Dense GEMM",
        "description": "Delegates dense GEMM directly to compiled NumPy/BLAS routines (`A @ B`, `np.matmul`, `np.dot`).",
        "trade_offs": "Optimal SIMD/cache efficiency on CPU; minimal custom fusion inside Python.",
    },
    "gemm_ikj_loop": {
        "name": "Cache-Aware i-k-j Loop Ordering",
        "description": "Reorders nested loops to stream contiguous rows of B during accumulation.",
        "trade_offs": "Improves spatial locality conceptually, though Python loop overhead can dominate.",
    },
    "gemm_blocked_tiling": {
        "name": "Tiled / Blocked Matrix Multiplication",
        "description": "Partitions rows, columns, and inner dimension into fixed-size cache tiles.",
        "trade_offs": "Improves L1/L2 reuse on large workloads; loop bookkeeping overhead on small matrices.",
    },
    "gemm_memory_locality": {
        "name": "Memory-Locality Optimized GEMM",
        "description": "Ensures contiguous memory layout (`ascontiguousarray`, transpose, copy) before multiply.",
        "trade_offs": "Reduces strided cache misses at the cost of a potential layout copy.",
    },
    "gemm_reduced_allocations": {
        "name": "Reduced Intermediate Allocations",
        "description": "Preallocates output buffer (`np.empty`/`np.zeros`/`out=`) to avoid temporary copies.",
        "trade_offs": "Lowers peak memory usage; requires careful shape/dtype matching.",
    },
    "gemm_hybrid_or_custom": {
        "name": "Hybrid / Custom GEMM Strategy",
        "description": "Dispatches across multiple strategies (e.g., by matrix dimensions) or custom logic.",
        "trade_offs": "Requires verification and benchmarking across target input sizes.",
    },
    "reduction_numpy_sum": {
        "name": "Compiled NumPy Sum Reduction",
        "description": "Delegates reduction to `np.sum` or `np.add.reduce`.",
        "trade_offs": "Fast SIMD reduction; limited customization.",
    },
    "reduction_pairwise_tree": {
        "name": "Pairwise / Tree Reduction",
        "description": "Combines elements hierarchically to improve numerical accuracy and parallelism.",
        "trade_offs": "Lower rounding error than naive sequential sum; overhead in Python.",
    },
    "reduction_compensated": {
        "name": "Compensated Summation",
        "description": "Uses Kahan/Neumaier compensation to reduce floating-point drift.",
        "trade_offs": "Higher accuracy at extra arithmetic cost.",
    },
    "reduction_scalar_loop": {
        "name": "Scalar Loop Reduction",
        "description": "Explicit Python loop accumulating elements sequentially.",
        "trade_offs": "Zero temporary arrays, slower due to interpreter overhead.",
    },
    "scan_numpy_cumsum": {
        "name": "Compiled NumPy Cumulative Sum",
        "description": "Delegates scan to `np.cumsum` or `np.add.accumulate`.",
        "trade_offs": "Fast vectorized execution; minimal fusion flexibility.",
    },
    "scan_blocked": {
        "name": "Blocked / Chunked Prefix Scan",
        "description": "Processes scan in cache-friendly chunks with running offset propagation.",
        "trade_offs": "Better locality conceptually; extra bookkeeping on small arrays.",
    },
    "scan_scalar_loop": {
        "name": "Scalar Loop Prefix Scan",
        "description": "Sequential Python loop writing prefix sums into preallocated output.",
        "trade_offs": "Transparent and low temp memory, slower in Python.",
    },
    "fir_numpy_convolve": {
        "name": "Compiled NumPy Convolution",
        "description": "Delegates 1D FIR filtering to `np.convolve(..., mode='same')`.",
        "trade_offs": "Exact mode='same' centering and fast C implementation.",
    },
    "fir_fft_overlap": {
        "name": "FFT-Based Convolution",
        "description": "Computes convolution in the frequency domain via `np.fft`.",
        "trade_offs": "Faster for very large kernels; FFT overhead and small rounding error for short taps.",
    },
    "fir_vectorized_window": {
        "name": "Vectorized Window / Dot Convolution",
        "description": "Uses sliding-window views or reversed-kernel dot products.",
        "trade_offs": "Good balance for medium filters; watch boundary padding.",
    },
    "fir_scalar_loop": {
        "name": "Scalar Loop FIR Filter",
        "description": "Explicit nested Python loops computing mode='same' taps.",
        "trade_offs": "Matches baseline; slow due to Python nested loops.",
    },
    "fd_vectorized_slice": {
        "name": "Vectorized Slice Central Difference",
        "description": "Computes `(values[2:] - values[:-2]) * 0.5` using NumPy slicing.",
        "trade_offs": "Very fast and concise; creates temporary difference buffer.",
    },
    "fd_preallocated": {
        "name": "Preallocated Output Buffer Stencil",
        "description": "Uses `np.empty` / `out=` to reduce intermediate allocations.",
        "trade_offs": "Lower peak memory; slightly more verbose.",
    },
    "fd_scalar_loop": {
        "name": "Scalar Loop Finite Difference",
        "description": "Explicit Python loop computing central differences elementwise.",
        "trade_offs": "Zero temp arrays; slow interpreter overhead.",
    },
    "hybrid_or_custom": {
        "name": "Hybrid / Custom Strategy",
        "description": "Custom implementation that does not clearly match a single canonical Sparse GEMM category.",
        "trade_offs": "Requires empirical verification and benchmarking to assess behavior.",
    },
}


class StrategyClassification(BaseModel):
    category: StrategyCategory
    name: str
    description: str
    trade_offs: str
    evidence_source: Literal["ast_verified"] = "ast_verified"
    ast_signals: list[str]
    claimed_note: str | None = None
    claim_matches_ast: bool | None = None


def _max_loop_depth(node: ast.AST, depth: int = 0) -> int:
    if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
        depth += 1
    best = depth
    for child in ast.iter_child_nodes(node):
        best = max(best, _max_loop_depth(child, depth))
    return best


def classify_candidate_strategy(
    source_code: str,
    claimed_note: str | None = None,
    operator_code: str = "sparse-gemm",
) -> StrategyClassification:
    """Classify a candidate using AST structure rather than trusting LLM claims."""
    try:
        tree = ast.parse(source_code)
    except SyntaxError:
        meta = STRATEGY_TAXONOMY["hybrid_or_custom"]
        return StrategyClassification(
            category="hybrid_or_custom",
            name=meta["name"],
            description=meta["description"],
            trade_offs=meta["trade_offs"],
            ast_signals=["syntax_error"],
            claimed_note=claimed_note,
            claim_matches_ast=False if claimed_note else None,
        )

    attrs: set[str] = set()
    names: set[str] = set()
    has_matmul = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            attrs.add(node.attr)
        elif isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.MatMult):
            has_matmul = True

    loop_depth = _max_loop_depth(tree)
    signals: list[str] = []
    if has_matmul:
        signals.append("matmul_operator")
    if "dot" in attrs:
        signals.append("dot_call")
    if "indptr" in attrs or "indices" in attrs:
        signals.append("csr_pointer_access")
    if "bincount" in attrs or "add" in attrs or "multiply" in attrs:
        signals.append("vectorized_numpy_op")
    if "block" in " ".join(names).lower() or "tile" in " ".join(names).lower() or "chunk" in " ".join(names).lower():
        signals.append("blocking_identifiers")
    if "empty" in attrs or "zeros" in attrs or "prealloc" in " ".join(names).lower():
        signals.append("buffer_allocation")
    if loop_depth >= 2:
        signals.append(f"nested_loops_depth_{loop_depth}")

    if operator_code == "dot-product":
        id_str = " ".join(names).lower()
        if any(k in id_str for k in ("kahan", "comp", "chunk", "block")):
            category = "dot_compensated_or_blocked"
            signals.append("compensated_or_chunked_identifiers")
        elif (has_matmul or "dot" in attrs or "inner" in attrs or "vdot" in attrs) and loop_depth == 0:
            category = "dot_numpy_blas"
        elif "einsum" in attrs or ("sum" in attrs and "multiply" in attrs) or ("sum" in attrs and loop_depth == 0):
            category = "dot_vectorized_sum"
            signals.append("vectorized_sum_or_einsum")
        elif "sum" in names and loop_depth == 0:
            category = "dot_builtin_sum"
            signals.append("builtin_sum_call")
        elif loop_depth >= 1:
            category = "dot_scalar_loop"
            signals.append(f"scalar_loop_depth_{loop_depth}")
        else:
            category = "hybrid_or_custom"
        claim_matches = None
        if claimed_note:
            low = claimed_note.lower()
            if category == "dot_numpy_blas":
                claim_matches = any(k in low for k in ("dot", "blas", "matmul", "inner", "vdot"))
            elif category == "dot_vectorized_sum":
                claim_matches = any(k in low for k in ("sum", "einsum", "vector", "multiply"))
            elif category == "dot_scalar_loop":
                claim_matches = any(k in low for k in ("loop", "scalar", "iter"))
            elif category == "dot_builtin_sum":
                claim_matches = any(k in low for k in ("sum", "zip", "map", "builtin"))
            else:
                claim_matches = True
        meta = STRATEGY_TAXONOMY[category]
        return StrategyClassification(
            category=category,
            name=meta["name"],
            description=meta["description"],
            trade_offs=meta["trade_offs"],
            ast_signals=signals or ["no_specific_signals"],
            claimed_note=claimed_note,
            claim_matches_ast=claim_matches,
        )

    if operator_code == "layer-normalization":
        id_str = " ".join(names).lower()
        if "welford" in id_str or ("m2" in id_str and loop_depth >= 1):
            category = "ln_welford_online"
            signals.append("welford_online_identifiers")
        elif "float64" in names or "float64" in attrs:
            category = "ln_float64_accumulation"
            signals.append("float64_promotion")
        elif "inv_std" in id_str or "inv_scale" in id_str or "rstd" in id_str:
            category = "ln_fused_single_pass"
            signals.append("fused_inv_std")
        elif loop_depth >= 1:
            category = "ln_scalar_loops"
            signals.append(f"scalar_loop_depth_{loop_depth}")
        elif "centered" in id_str or "shifted" in id_str or "diff" in id_str:
            category = "ln_centered_two_pass"
            signals.append("explicit_centered_pass")
        elif "mean" in attrs or "var" in attrs or "std" in attrs:
            category = "ln_vectorized_numpy"
            signals.append("numpy_reduction")
        else:
            category = "hybrid_or_custom"
        claim_matches = None
        if claimed_note:
            low = claimed_note.lower()
            if category == "ln_welford_online":
                claim_matches = "welford" in low or "online" in low
            elif category == "ln_vectorized_numpy":
                claim_matches = any(k in low for k in ("vector", "numpy", "mean", "var"))
            elif category == "ln_scalar_loops":
                claim_matches = "loop" in low or "scalar" in low
            elif category == "ln_float64_accumulation":
                claim_matches = "float64" in low or "double" in low or "precision" in low
            else:
                claim_matches = True
        meta = STRATEGY_TAXONOMY[category]
        return StrategyClassification(
            category=category,
            name=meta["name"],
            description=meta["description"],
            trade_offs=meta["trade_offs"],
            ast_signals=signals or ["no_specific_signals"],
            claimed_note=claimed_note,
            claim_matches_ast=claim_matches,
        )

    if operator_code == "blocked-gemm":
        id_str = " ".join(names).lower()
        if any(k in id_str for k in ("block", "tile", "chunk")):
            category = "gemm_blocked_tiling"
            signals.append("blocking_identifiers")
        elif "ascontiguousarray" in attrs or "copy" in attrs:
            category = "gemm_memory_locality"
            signals.append("contiguous_layout_call")
        elif (has_matmul or "matmul" in attrs or "dot" in attrs) and loop_depth == 0:
            category = "gemm_blas_dispatch"
        elif loop_depth >= 2 and ("empty" in attrs or "zeros" in attrs):
            category = "gemm_ikj_loop"
            signals.append(f"loop_depth_{loop_depth}")
        elif "empty" in attrs or "zeros" in attrs:
            category = "gemm_reduced_allocations"
        else:
            category = "gemm_hybrid_or_custom"
        meta = STRATEGY_TAXONOMY[category]
        return StrategyClassification(
            category=category,
            name=meta["name"],
            description=meta["description"],
            trade_offs=meta["trade_offs"],
            ast_signals=signals or ["no_specific_signals"],
            claimed_note=claimed_note,
            claim_matches_ast=None if not claimed_note else True,
        )

    if operator_code == "tree-reduction":
        id_str = " ".join(names).lower()
        if any(k in id_str for k in ("kahan", "neumaier", "compens")):
            category = "reduction_compensated"
        elif any(k in id_str for k in ("pair", "tree", "split", "half")):
            category = "reduction_pairwise_tree"
        elif ("sum" in attrs or "reduce" in attrs) and loop_depth == 0:
            category = "reduction_numpy_sum"
        elif loop_depth >= 1:
            category = "reduction_scalar_loop"
        else:
            category = "hybrid_or_custom"
        meta = STRATEGY_TAXONOMY[category]
        return StrategyClassification(
            category=category,
            name=meta["name"],
            description=meta["description"],
            trade_offs=meta["trade_offs"],
            ast_signals=signals or ["no_specific_signals"],
            claimed_note=claimed_note,
            claim_matches_ast=None if not claimed_note else True,
        )

    if operator_code == "prefix-scan":
        id_str = " ".join(names).lower()
        if ("cumsum" in attrs or "accumulate" in attrs) and loop_depth == 0:
            category = "scan_numpy_cumsum"
        elif any(k in id_str for k in ("block", "chunk", "tile")):
            category = "scan_blocked"
        elif loop_depth >= 1:
            category = "scan_scalar_loop"
        else:
            category = "hybrid_or_custom"
        meta = STRATEGY_TAXONOMY[category]
        return StrategyClassification(
            category=category,
            name=meta["name"],
            description=meta["description"],
            trade_offs=meta["trade_offs"],
            ast_signals=signals or ["no_specific_signals"],
            claimed_note=claimed_note,
            claim_matches_ast=None if not claimed_note else True,
        )

    if operator_code == "fir-convolution":
        if "convolve" in attrs and loop_depth == 0:
            category = "fir_numpy_convolve"
        elif "fft" in attrs or "rfft" in attrs:
            category = "fir_fft_overlap"
        elif loop_depth >= 2:
            category = "fir_scalar_loop"
        elif "sliding_window_view" in attrs or "dot" in attrs:
            category = "fir_vectorized_window"
        else:
            category = "hybrid_or_custom"
        meta = STRATEGY_TAXONOMY[category]
        return StrategyClassification(
            category=category,
            name=meta["name"],
            description=meta["description"],
            trade_offs=meta["trade_offs"],
            ast_signals=signals or ["no_specific_signals"],
            claimed_note=claimed_note,
            claim_matches_ast=None if not claimed_note else True,
        )

    if operator_code == "finite-difference":
        if loop_depth >= 1:
            category = "fd_scalar_loop"
        elif "empty" in attrs or "subtract" in attrs:
            category = "fd_preallocated"
        elif loop_depth == 0:
            category = "fd_vectorized_slice"
        else:
            category = "hybrid_or_custom"
        meta = STRATEGY_TAXONOMY[category]
        return StrategyClassification(
            category=category,
            name=meta["name"],
            description=meta["description"],
            trade_offs=meta["trade_offs"],
            ast_signals=signals or ["no_specific_signals"],
            claimed_note=claimed_note,
            claim_matches_ast=None if not claimed_note else True,
        )

    if (has_matmul or "dot" in attrs) and loop_depth == 0:
        category: StrategyCategory = "csr_direct_dispatch"
    elif "blocking_identifiers" in signals and loop_depth >= 1:
        category = "memory_locality_blocking"
    elif "csr_pointer_access" in signals and "vectorized_numpy_op" in signals:
        category = "vectorized_accumulation"
    elif "csr_pointer_access" in signals and loop_depth >= 1:
        category = "csr_traversal_opt"
    elif "vectorized_numpy_op" in signals:
        category = "vectorized_accumulation"
    elif loop_depth >= 2:
        category = "loop_restructuring"
    elif "buffer_allocation" in signals and "toarray" not in attrs:
        category = "reduced_allocations"
    else:
        category = "hybrid_or_custom"

    claim_matches: bool | None = None
    if claimed_note:
        low = claimed_note.lower()
        if category == "csr_direct_dispatch":
            claim_matches = any(k in low for k in ("matmul", "dot", "direct", "scipy", "c-ext", "compiled"))
        elif category == "csr_traversal_opt":
            claim_matches = any(k in low for k in ("csr", "indptr", "gustavson", "sparse", "traversal", "loop"))
        elif category == "memory_locality_blocking":
            claim_matches = any(k in low for k in ("block", "tile", "chunk", "cache"))
        elif category == "vectorized_accumulation":
            claim_matches = any(k in low for k in ("vector", "numpy", "broadcast", "scatter", "bincount"))
        else:
            claim_matches = True

    meta = STRATEGY_TAXONOMY[category]
    return StrategyClassification(
        category=category,
        name=meta["name"],
        description=meta["description"],
        trade_offs=meta["trade_offs"],
        ast_signals=signals or ["no_specific_signals"],
        claimed_note=claimed_note,
        claim_matches_ast=claim_matches,
    )
