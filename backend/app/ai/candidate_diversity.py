import ast
from collections import Counter

from pydantic import BaseModel, Field

from app.ai.strategy_taxonomy import classify_candidate_strategy


class NearDuplicatePair(BaseModel):
    candidate_a_id: str
    candidate_b_id: str
    ast_similarity: float


class BatchDiversityReport(BaseModel):
    total_candidates: int
    valid_unique_candidates: int
    exact_duplicates: int
    near_duplicate_pairs: list[NearDuplicatePair] = Field(default_factory=list)
    strategy_coverage: dict[str, int] = Field(default_factory=dict)
    distinct_strategies: int = 0
    mean_pairwise_similarity: float | None = None
    diversity_score: float = 0.0
    diagnostics: list[str] = Field(default_factory=list)


def ast_structural_bigrams(source_code: str) -> Counter[str]:
    """Extract normalized AST (parent_type->child_type) bigrams, invariant to comments, whitespace, and names."""
    try:
        tree = ast.parse(source_code)
    except SyntaxError:
        return Counter()
    bigrams: Counter[str] = Counter()
    for parent in ast.walk(tree):
        p_type = type(parent).__name__
        for child in ast.iter_child_nodes(parent):
            c_type = type(child).__name__
            bigrams[f"{p_type}->{c_type}"] += 1
    return bigrams


def ast_similarity(source_a: str, source_b: str) -> float:
    """Compute multiset Jaccard similarity in [0.0, 1.0] over AST structural bigrams."""
    a = ast_structural_bigrams(source_a)
    b = ast_structural_bigrams(source_b)
    if not a and not b:
        return 0.0
    intersection = sum((a & b).values())
    union = sum((a | b).values())
    return round(intersection / union, 4) if union > 0 else 0.0


def analyze_batch_diversity(
    candidates: list[dict],
    *,
    operator_code: str = "sparse-gemm",
    near_duplicate_threshold: float = 0.90,
) -> BatchDiversityReport:
    """Analyze true AST-level diversity and strategy coverage across a candidate batch."""
    exact_dups = sum(1 for c in candidates if c.get("is_duplicate"))
    valid_unique = [
        c for c in candidates
        if c.get("generation_status") == "succeeded"
        and c.get("validation_status") == "valid"
        and not c.get("is_duplicate")
        and isinstance(c.get("source_code"), str)
        and c.get("source_code", "").strip()
    ]

    coverage: Counter[str] = Counter()
    for c in valid_unique:
        cls = classify_candidate_strategy(c["source_code"], c.get("strategy_note"), operator_code=operator_code)
        coverage[cls.category] += 1

    near_pairs: list[NearDuplicatePair] = []
    similarities: list[float] = []
    for i in range(len(valid_unique)):
        for j in range(i + 1, len(valid_unique)):
            sim = ast_similarity(valid_unique[i]["source_code"], valid_unique[j]["source_code"])
            similarities.append(sim)
            if sim >= near_duplicate_threshold:
                near_pairs.append(
                    NearDuplicatePair(
                        candidate_a_id=str(valid_unique[i].get("candidate_id", "")),
                        candidate_b_id=str(valid_unique[j].get("candidate_id", "")),
                        ast_similarity=sim,
                    )
                )

    mean_sim = round(sum(similarities) / len(similarities), 4) if similarities else None
    distinct_strats = len(coverage)
    if not valid_unique:
        diversity_score = 0.0
    elif len(valid_unique) == 1:
        diversity_score = 0.0
    else:
        sim_factor = 1.0 - (mean_sim if mean_sim is not None else 0.0)
        strat_factor = min(distinct_strats / max(len(valid_unique), 1), 1.0)
        diversity_score = round(0.6 * sim_factor + 0.4 * strat_factor, 4)

    diagnostics: list[str] = []
    if exact_dups > 0:
        diagnostics.append(f"{exact_dups} exact AST duplicate(s) detected and skipped from verification.")
    if near_pairs:
        diagnostics.append(
            f"{len(near_pairs)} near-duplicate pair(s) exceeded AST similarity threshold {near_duplicate_threshold:.2f}."
        )
    if len(valid_unique) >= 2 and distinct_strats == 1:
        only_strat = next(iter(coverage.keys()))
        diagnostics.append(f"All valid candidates mapped to a single strategy category: {only_strat}.")
    if not diagnostics and valid_unique:
        diagnostics.append("Healthy structural diversity observed across unique valid candidates.")

    return BatchDiversityReport(
        total_candidates=len(candidates),
        valid_unique_candidates=len(valid_unique),
        exact_duplicates=exact_dups,
        near_duplicate_pairs=near_pairs,
        strategy_coverage=dict(coverage),
        distinct_strategies=distinct_strats,
        mean_pairwise_similarity=mean_sim,
        diversity_score=diversity_score,
        diagnostics=diagnostics,
    )
