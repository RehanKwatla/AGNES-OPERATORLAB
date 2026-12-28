import math
import statistics

from app.engine.schemas import SampleStats

UNSTABLE_CV = 0.5
MIN_RELIABILITY_SAMPLES = 3


def summarize(samples: list[float], warmup_excluded: int) -> SampleStats:
    clean = [float(value) for value in samples]
    if any(not math.isfinite(value) for value in clean):
        raise ValueError("Benchmark samples must all be finite; invalid samples cannot be summarized.")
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
    """Return sample stdev / median, or None when the supplied set is invalid/undefined.

    Non-finite values invalidate the statistic. Filtering them would make the
    reported dispersion describe a different sample set than the stored count.
    """
    try:
        clean = [float(value) for value in samples]
    except (TypeError, ValueError, OverflowError):
        return None
    if any(not math.isfinite(value) for value in clean):
        return None
    if len(clean) < 2:
        return None
    median = statistics.median(clean)
    if median <= 0:
        return None
    return float(statistics.stdev(clean) / median)
