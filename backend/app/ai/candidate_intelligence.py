import difflib
import math
import statistics
from typing import Literal

from pydantic import BaseModel, Field

from app.ai.candidate_diversity import BatchDiversityReport, analyze_batch_diversity
from app.ai.strategy_taxonomy import StrategyClassification, classify_candidate_strategy


class BenchmarkStability(BaseModel):
    sample_count: int
    median_seconds: float | None = None
    min_seconds: float | None = None
    max_seconds: float | None = None
    iqr_seconds: float | None = None
    cv: float | None = None
    rating: Literal["stable", "moderate", "noisy", "insufficient_samples"]


class CandidateIntelligenceItem(BaseModel):
    candidate_id: str
    strategy: StrategyClassification
    diff_added_lines: int = 0
    diff_removed_lines: int = 0
    verification_status: str
    execution_status: str
    outcome_explanation: str
    speedup: float | None = None
    rank: int | None = None
    stability: BenchmarkStability | None = None


class BatchIntelligenceReport(BaseModel):
    batch_id: str
    status: str
    diversity: BatchDiversityReport
    candidates: list[CandidateIntelligenceItem] = Field(default_factory=list)
    winner_summary: str
    measured_evidence_only: Literal[True] = True


def compute_benchmark_stability(samples: list[float] | None) -> BenchmarkStability:
    """Compute spread and stability rating directly from raw measured sample seconds."""
    if not samples or len(samples) == 0:
        return BenchmarkStability(sample_count=0, rating="insufficient_samples")
    clean = [float(x) for x in samples if isinstance(x, (int, float)) and math.isfinite(x) and x >= 0]
    if len(clean) == 0:
        return BenchmarkStability(sample_count=0, rating="insufficient_samples")
    med = statistics.median(clean)
    lo, hi = min(clean), max(clean)
    if len(clean) < 2:
        return BenchmarkStability(
            sample_count=len(clean),
            median_seconds=med,
            min_seconds=lo,
            max_seconds=hi,
            rating="insufficient_samples",
        )
    mean = statistics.fmean(clean)
    std = statistics.stdev(clean)
    cv = (std / mean) if mean > 0 else 0.0
    sorted_vals = sorted(clean)
    mid = len(sorted_vals) // 2
    q1 = statistics.median(sorted_vals[:mid])
    q3 = statistics.median(sorted_vals[mid + (len(sorted_vals) % 2) :])
    iqr = q3 - q1
    if cv < 0.05:
        rating: Literal["stable", "moderate", "noisy", "insufficient_samples"] = "stable"
    elif cv < 0.15:
        rating = "moderate"
    else:
        rating = "noisy"
    return BenchmarkStability(
        sample_count=len(clean),
        median_seconds=med,
        min_seconds=lo,
        max_seconds=hi,
        iqr_seconds=iqr,
        cv=round(cv, 4),
        rating=rating,
    )


def _diff_counts(baseline_source: str | None, candidate_source: str) -> tuple[int, int]:
    if not baseline_source:
        return 0, 0
    added = 0
    removed = 0
    for line in difflib.unified_diff(baseline_source.splitlines(), candidate_source.splitlines(), lineterm=""):
        if line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1
    return added, removed


def summarize_batch_intelligence(
    *,
    batch_id: str,
    status: str,
    candidates: list[dict],
    operator_code: str = "sparse-gemm",
    baseline_source: str | None = None,
    winner_candidate_id: str | None = None,
) -> BatchIntelligenceReport:
    """Build an evidence-backed intelligence report for a candidate batch."""
    diversity = analyze_batch_diversity(candidates, operator_code=operator_code)
    items: list[CandidateIntelligenceItem] = []

    for c in candidates:
        cand_id = str(c.get("candidate_id", ""))
        src = str(c.get("source_code") or "")
        strategy = classify_candidate_strategy(src, c.get("strategy_note"), operator_code=operator_code)
        added, removed = _diff_counts(baseline_source, src) if src else (0, 0)
        ev = c.get("evaluation") or {}
        exec_status = str(ev.get("execution_status") or "not_run")
        ver_status = str(ev.get("verification_status") or "not_run")
        verified = exec_status == "succeeded" and ver_status == "pass"

        if c.get("is_duplicate"):
            explanation = "Skipped: exact AST duplicate of an earlier candidate in this batch."
        elif c.get("validation_status") != "valid":
            explanation = f"Rejected before execution ({c.get('validation_status')}): {c.get('validation_error') or 'invalid candidate'}."
        elif verified:
            speedup = ev.get("speedup")
            explanation = (
                f"Passed numerical verification (max_abs_error={ev.get('max_abs_error')}). "
                f"Measured speedup vs baseline: {f'{speedup:.3f}x' if isinstance(speedup, (int, float)) else 'unavailable'}."
            )
        elif ver_status == "fail":
            explanation = f"Failed numerical verification (max_abs_error={ev.get('max_abs_error')}); excluded from ranking."
        else:
            explanation = f"Not verified ({exec_status}/{ver_status}): {ev.get('rejection_reason') or 'no comparable result'}."

        stability = compute_benchmark_stability(ev.get("candidate_sample_seconds")) if verified else None

        items.append(
            CandidateIntelligenceItem(
                candidate_id=cand_id,
                strategy=strategy,
                diff_added_lines=added,
                diff_removed_lines=removed,
                verification_status=ver_status,
                execution_status=exec_status,
                outcome_explanation=explanation,
                speedup=ev.get("speedup") if verified else None,
                rank=ev.get("rank") if verified else None,
                stability=stability,
            )
        )

    if winner_candidate_id:
        winner = next((i for i in items if i.candidate_id == winner_candidate_id), None)
        if winner:
            winner_summary = (
                f"Winner: {winner_candidate_id[:8]} ({winner.strategy.name}), "
                f"verified pass, speedup={f'{winner.speedup:.3f}x' if isinstance(winner.speedup, (int, float)) else '—'}, "
                f"stability={winner.stability.rating if winner.stability else 'unavailable'}."
            )
        else:
            winner_summary = f"Winner candidate {winner_candidate_id[:8]} passed verification."
    else:
        winner_summary = "No valid winner: no candidate passed syntax validation and numerical verification."

    return BatchIntelligenceReport(
        batch_id=batch_id,
        status=status,
        diversity=diversity,
        candidates=items,
        winner_summary=winner_summary,
    )
