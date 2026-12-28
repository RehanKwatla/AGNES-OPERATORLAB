import math
import statistics

from app.engine.schemas import SampleStats

UNSTABLE_CV = 0.5
MIN_RELIABILITY_SAMPLES = 3


def summarize(samples: list[float], warmup_excluded: int) -> SampleStats:
    clean = [float(value) for value in samples]
    if not clean:
        return SampleStats(
            samples=[],
            warmup_excluded=warmup_excluded,
            count=0,
            median=None,
            mean=None,
            stdev=None,
            minimum=None,
            maximum=None,
            unstable=False,
        )
    mean = statistics.fmean(clean)
    median = statistics.median(clean)
    stdev = statistics.stdev(clean) if len(clean) > 1 else 0.0
    scale = abs(median) if median else abs(mean)
    unstable = bool(scale > 0 and stdev / scale > UNSTABLE_CV and len(clean) >= 3)
    return SampleStats(
        samples=clean,
        warmup_excluded=warmup_excluded,
        count=len(clean),
        median=float(median),
        mean=float(mean),
        stdev=float(stdev),
        minimum=min(clean),
        maximum=max(clean),
        unstable=unstable,
    )


def speedup(baseline_median: float | None, candidate_median: float | None) -> float | None:
    if baseline_median is None or candidate_median is None:
        return None
    if not math.isfinite(baseline_median) or not math.isfinite(candidate_median):
        return None
    if candidate_median <= 0:
        return None
    return baseline_median / candidate_median


def runtime_improvement_percent(baseline_median: float | None, candidate_median: float | None) -> float | None:
    if baseline_median is None or candidate_median is None:
        return None
    if not math.isfinite(baseline_median) or not math.isfinite(candidate_median):
        return None
    if baseline_median <= 0:
        return None
    return ((baseline_median - candidate_median) / baseline_median) * 100.0


def coefficient_of_variation(samples: list[float]) -> float | None:
    """Return sample stdev / median for positive benchmark samples, or None if undefined."""
    clean = [float(value) for value in samples if math.isfinite(float(value))]
    if len(clean) < 2:
        return None
    median = statistics.median(clean)
    if median <= 0:
        return None
    return float(statistics.stdev(clean) / median)
