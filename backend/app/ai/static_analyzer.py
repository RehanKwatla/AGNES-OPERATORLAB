import ast

from app.ai.analysis_schemas import (
    OptimizationStrategy,
    StaticAnalysisResult,
    StaticFinding,
    SuggestedExperimentConfig,
)

# Catalog of executable operators synchronized with backend/app/core/catalog.py & registry.py
EXECUTABLE_OPERATORS = {
    "sparse-gemm": ("Sparse GEMM", "sparse_gemm", 2),
    "blocked-gemm": ("Blocked GEMM", "dense_gemm", 2),
    "dot-product": ("Dot product", "dot_product", 2),
    "layer-normalization": ("Layer normalization", "layer_norm", 2),
}

STRATEGIES: tuple[OptimizationStrategy, ...] = (
    OptimizationStrategy(
        id="sparse-csr-preservation",
        name="Preserve CSR Sparse Structure",
        category="sparse_data_structure",
        applicable_operators=["sparse-gemm"],
        rationale="Avoid converting CSR inputs to dense arrays when density is low; operate directly on non-zero entries.",
        trade_offs="Sparse indexing adds indirection overhead on very dense matrices (density > 0.5).",
    ),
    OptimizationStrategy(
        id="vectorized-blas",
        name="Vectorized BLAS / SciPy C-Extension Dispatch",
        category="vectorization",
        applicable_operators=["sparse-gemm", "blocked-gemm", "dot-product", "layer-normalization"],
        rationale="Replace Python scalar loops with compiled NumPy/SciPy routines (A @ B, np.dot, vectorized mean/variance).",
        trade_offs="Less fine-grained control over custom intermediate fusion; relies on installed BLAS/LAPACK backend.",
    ),
    OptimizationStrategy(
        id="cache-blocking-tiling",
        name="Cache-Aware Blocking / Tiling",
        category="blocking_tiling",
        applicable_operators=["blocked-gemm", "sparse-gemm"],
        rationale="Partition matrix dimensions into cache-resident tiles to reduce L1/L2 cache misses during inner-product reuse.",
        trade_offs="Pure Python tiling loops can be slower than BLAS unless implemented in vectorized chunks or native code.",
    ),
    OptimizationStrategy(
        id="loop-reordering",
        name="Loop Reordering & Hoisting",
        category="loop_optimization",
        applicable_operators=["sparse-gemm", "blocked-gemm", "layer-normalization"],
        rationale="Reorder loops (e.g., i-k-j) to improve contiguous memory access and hoist invariant expressions outside inner loops.",
        trade_offs="May slightly increase temporary accumulator memory footprint.",
    ),
    OptimizationStrategy(
        id="memory-locality-reduction",
        name="Contiguous Memory & Single-Pass Reduction",
        category="memory_locality",
        applicable_operators=["dot-product", "layer-normalization"],
        rationale="Fuse mean/variance or accumulate dot products over contiguous 1D slices to minimize memory bandwidth pressure.",
        trade_offs="Requires careful floating-point ordering to avoid catastrophic cancellation on large inputs.",
    ),
    OptimizationStrategy(
        id="parallel-dispatch",
        name="Thread/SIMD Parallelism (Where Supported)",
        category="parallelization",
        applicable_operators=["blocked-gemm", "sparse-gemm"],
        rationale="Leverage multi-threaded BLAS or row-partitioned execution on large problem sizes where overhead is amortized.",
        trade_offs="Thread startup overhead can regress runtime on small matrices (e.g., <= 64x64).",
    ),
)


def _max_loop_depth(node: ast.AST, current: int = 0) -> int:
    if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
        current += 1
    best = current
    for child in ast.iter_child_nodes(node):
        best = max(best, _max_loop_depth(child, current))
    return best


def _ast_identifiers(tree: ast.AST) -> tuple[set[str], set[str]]:
    """Collect real identifier names and attribute names from AST (ignoring comments & strings)."""
    names: set[str] = set()
    attrs: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            attrs.add(node.attr)
        elif isinstance(node, ast.alias):
            names.add((node.asname or node.name).split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                names.add(alias.asname or alias.name)
    return names, attrs


def _detect_operator(tree: ast.Module, _source: str, operator_hint: str | None) -> tuple[str, str | None, str | None, list[str]]:
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    func_name = funcs[0].name if funcs else None
    params = (
        [a.arg for a in funcs[0].args.posonlyargs] + [a.arg for a in funcs[0].args.args]
        if funcs
        else []
    )
    names, attrs = _ast_identifiers(tree)

    if func_name == "sparse_gemm" or operator_hint == "sparse-gemm":
        return "Sparse GEMM", "sparse-gemm", func_name, params
    if func_name == "dense_gemm" or operator_hint == "blocked-gemm":
        return "Blocked GEMM", "blocked-gemm", func_name, params
    if func_name == "dot_product" or operator_hint == "dot-product":
        return "Dot product", "dot-product", func_name, params
    if func_name == "layer_norm" or operator_hint == "layer-normalization":
        return "Layer normalization", "layer-normalization", func_name, params
    if "csr_matrix" in names or "indptr" in attrs:
        return "Sparse GEMM", "sparse-gemm", func_name, params
    return "Unrecognized numerical operator", None, func_name, params


def _detect_data_structures(tree: ast.AST) -> list[str]:
    names, attrs = _ast_identifiers(tree)
    found: list[str] = []
    if "csr_matrix" in names:
        found.append("SciPy CSR sparse matrix")
    if "csc_matrix" in names:
        found.append("SciPy CSC sparse matrix")
    if "indptr" in attrs or "indices" in attrs:
        found.append("CSR indptr/indices arrays")
    if "ndarray" in names or "ndarray" in attrs:
        found.append("NumPy dense ndarray")
    if "zeros" in attrs:
        found.append("NumPy dense accumulator")
    if "array" in attrs:
        found.append("NumPy array")
    return found or ["Generic Python objects"]


def _complexity_and_memory(op_code: str | None, loop_depth: int, attrs: set[str]) -> tuple[str, str]:
    if "toarray" in attrs and op_code == "sparse-gemm":
        return "O(rows * cols) dense conversion", "Dense materialization (high memory overhead on sparse inputs)"
    if op_code == "sparse-gemm":
        if loop_depth >= 3:
            return "O(nnz(A) * avg_nnz_row(B)) via Python loops", "Irregular sparse gather/scatter (interpreter-bound)"
        return "SpGEMM (data-dependent on nnz)", "Compressed sparse row (CSR) access"
    if op_code == "blocked-gemm":
        if loop_depth >= 3:
            return "O(rows * cols * inner) triple loop", "Potential cache-strided inner access"
        return "O(n^3) dense matrix multiplication", "Contiguous/BLAS-managed dense access"
    if op_code in {"dot-product", "layer-normalization"}:
        return "O(n)", "Sequential 1D vector scan"
    return f"Unknown (loop depth {loop_depth})", "Unclassified"


def analyze_code_static(
    source_code: str,
    *,
    operator_hint: str | None = None,
    rows: int | None = None,
    cols: int | None = None,
    inner_dim: int | None = None,
    density: float | None = None,
) -> StaticAnalysisResult:
    """Perform safe AST-based static analysis without executing user code."""
    try:
        tree = ast.parse(source_code)
    except SyntaxError as exc:
        return StaticAnalysisResult(
            detected_operator="Syntax error",
            operator_code=None,
            executable=False,
            candidate_generation_supported=False,
            function_name=None,
            complexity_estimate="N/A",
            memory_pattern="N/A",
            findings=[
                StaticFinding(
                    severity="high",
                    category="syntax",
                    title="Python syntax error",
                    evidence=f"SyntaxError at line {exc.lineno}: {exc.msg}",
                    line_number=exc.lineno,
                )
            ],
        )

    op_name, op_code, func_name, params = _detect_operator(tree, source_code, operator_hint)
    _names, attrs = _ast_identifiers(tree)
    from app.core.capabilities import generation_supported_operators

    executable = op_code in EXECUTABLE_OPERATORS
    candidate_gen_supported = op_code in generation_supported_operators()
    loop_depth = _max_loop_depth(tree)
    data_structures = _detect_data_structures(tree)
    complexity, memory_pattern = _complexity_and_memory(op_code, loop_depth, attrs)

    findings: list[StaticFinding] = []
    if loop_depth >= 2:
        findings.append(
            StaticFinding(
                severity="high" if loop_depth >= 3 else "medium",
                category="loop",
                title=f"Nested Python loops detected (depth {loop_depth})",
                evidence="Interpreter loop overhead typically dominates numerical work at depth >= 2.",
            )
        )
    if "toarray" in attrs and op_code == "sparse-gemm":
        findings.append(
            StaticFinding(
                severity="high",
                category="memory",
                title="Dense matrix materialization via .toarray()",
                evidence="Converting sparse CSR matrices to dense arrays can exhaust memory and lose sparsity benefits.",
            )
        )
    if "zeros" in attrs and op_code == "sparse-gemm":
        findings.append(
            StaticFinding(
                severity="medium",
                category="data_structure",
                title="Dense accumulator allocated in sparse kernel",
                evidence="np.zeros allocates O(rows * cols) dense storage even when output is sparse.",
            )
        )
    if executable and op_code is not None:
        _label, expected_fn, expected_args = EXECUTABLE_OPERATORS[op_code]
        if func_name != expected_fn or len(params) != expected_args:
            findings.append(
                StaticFinding(
                    severity="medium",
                    category="signature",
                    title="Entry-point signature mismatch",
                    evidence=f"Expected `{expected_fn}` with {expected_args} positional arguments; found `{func_name}({', '.join(params)})`.",
                )
            )

    recommended = [
        s for s in STRATEGIES if op_code is not None and op_code in s.applicable_operators
    ] if op_code else []

    suggested = None
    if executable and op_code is not None:
        suggested = SuggestedExperimentConfig(
            operator_code=op_code,
            rows=rows or (64 if op_code in {"sparse-gemm", "blocked-gemm"} else 256),
            cols=cols or (64 if op_code in {"sparse-gemm", "blocked-gemm"} else 1),
            inner_dim=inner_dim or (64 if op_code in {"sparse-gemm", "blocked-gemm"} else 1),
            density=(density if density is not None else 0.2) if op_code == "sparse-gemm" else None,
            dtype="float64",
            atol=1e-6,
        )

    return StaticAnalysisResult(
        detected_operator=op_name,
        operator_code=op_code,
        executable=executable,
        candidate_generation_supported=candidate_gen_supported,
        function_name=func_name,
        parameters=params,
        data_structures=data_structures,
        loop_nesting_depth=loop_depth,
        complexity_estimate=complexity,
        memory_pattern=memory_pattern,
        findings=findings,
        recommended_strategies=recommended,
        suggested_experiment=suggested,
    )
