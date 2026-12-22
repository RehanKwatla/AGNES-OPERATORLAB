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


def classify_candidate_strategy(source_code: str, claimed_note: str | None = None) -> StrategyClassification:
    """Classify a Sparse GEMM candidate using AST structure rather than trusting LLM claims."""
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
