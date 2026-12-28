"""Advisory benchmark reliability signals; they never change trust or correctness."""
import math
import statistics
from collections.abc import Sequence

from app.engine.benchmarking.statistics import MIN_RELIABILITY_SAMPLES, UNSTABLE_CV, coefficient_of_variation

HIGH_LOAD_PER_CPU = 1.0
MODIFIED_Z_OUTLIER_THRESHOLD = 3.5


def _sample_summary(samples: Sequence[float] | None) -> dict:
    if samples is None:
        return {
            "raw_count": None, "finite_count": None, "invalid_count": None,
            "cv": None, "outlier_count": None, "validity": "missing",
        }
    finite: list[float] = []
    invalid = 0
    for value in samples:
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            invalid += 1
            continue
        if math.isfinite(number):
            finite.append(number)
        else:
            invalid += 1

    # A statistic over a silently filtered subset would be misleading. Keep
    # finite_count for diagnosis, but only publish statistics for wholly valid data.
    wholly_finite = invalid == 0
    outlier_count = _modified_z_outlier_count(finite) if wholly_finite else None
    return {
        "raw_count": len(samples),
        "finite_count": len(finite),
        "invalid_count": invalid,
        "cv": coefficient_of_variation(finite) if wholly_finite else None,
        "outlier_count": outlier_count,
        "validity": "invalid" if invalid else ("empty" if not samples else "valid"),
    }


def _modified_z_outlier_count(values: list[float]) -> int | None:
    """Count robust outliers using modified z-score (median/MAD), when n >= 3.

    The 3.5 cutoff is the conventional screening threshold for modified z-scores.
    If MAD is zero, values differing from a repeated median by more than a
    scale-aware floating-point tolerance are counted; this catches isolated
    spikes in otherwise identical timing samples without changing the CV rule.
    This is an advisory flag, not a claim of a calibrated false-positive rate.
    """
    if len(values) < MIN_RELIABILITY_SAMPLES:
        return None
    median = statistics.median(values)
    deviations = [abs(value - median) for value in values]
    mad = statistics.median(deviations)
    if mad == 0:
        tolerance = max(abs(median) * 1e-9, 1e-12)
        return sum(deviation > tolerance for deviation in deviations)
    return sum((0.67448975 * deviation / mad) > MODIFIED_Z_OUTLIER_THRESHOLD for deviation in deviations)


def classify_reliability(
    baseline_samples: Sequence[float] | None,
    candidate_samples: Sequence[float] | None,
    environment: dict,
    *,
    comparison_status: str = "unknown",
) -> dict:
    baseline = _sample_summary(baseline_samples)
    candidate = _sample_summary(candidate_samples)
    signals: list[str] = []

    load_1m = environment.get("host_load_average_1m")
    cpu_count = environment.get("effective_cpu_count")
    load_per_cpu = None
    if isinstance(load_1m, (int, float)) and not isinstance(load_1m, bool) and isinstance(cpu_count, int) and cpu_count > 0:
        load_per_cpu = float(load_1m) / cpu_count
        if load_per_cpu > HIGH_LOAD_PER_CPU:
            signals.append("host_load_above_effective_cpu_count")

    memory_available = environment.get("memory_available_bytes")
    memory_total = environment.get("memory_total_bytes")
    memory_available_ratio = None
    if (
        isinstance(memory_available, int)
        and isinstance(memory_total, int)
        and memory_available >= 0
        and memory_total > 0
    ):
        memory_available_ratio = memory_available / memory_total
        if memory_available_ratio < 0.05:
            signals.append("host_available_memory_below_five_percent")

    for side, summary in (("baseline", baseline), ("candidate", candidate)):
        count = summary["raw_count"]
        if summary["invalid_count"]:
            signals.append(f"{side}_samples_non_finite_or_invalid")
        if summary["cv"] is not None and count is not None and count >= MIN_RELIABILITY_SAMPLES:
            if summary["cv"] > UNSTABLE_CV:
                signals.append(f"{side}_sample_dispersion_high")
        if summary["outlier_count"]:
            signals.append(f"{side}_outliers_detected")

    counts = {"baseline": baseline["raw_count"], "candidate": candidate["raw_count"]}
    enough_samples = all(count is not None and count >= MIN_RELIABILITY_SAMPLES for count in counts.values())
    if signals:
        status = "noisy"
    elif not enough_samples:
        status = "insufficient_data"
    else:
        status = "stable"

    both_missing = baseline_samples is None and candidate_samples is None
    both_empty = baseline_samples is not None and candidate_samples is not None and not baseline_samples and not candidate_samples
    raw_status = (
        "missing" if both_missing
        else "empty" if both_empty
        else "partial" if baseline_samples is None or candidate_samples is None or not baseline_samples or not candidate_samples
        else "populated"
    )
    # A mixed finite/non-finite array is still raw data retained, while invalidity
    # is reported independently through sample_validity_status and invalid counts.
    raw_retained = baseline_samples is not None and candidate_samples is not None and bool(baseline_samples) and bool(candidate_samples)
    validity = "invalid" if "invalid" in (baseline["validity"], candidate["validity"]) else (
        "missing" if "missing" in (baseline["validity"], candidate["validity"]) else (
            "empty" if "empty" in (baseline["validity"], candidate["validity"]) else "valid"
        )
    )

    return {
        "status": status,
        "sample_counts": counts,
        "raw_sample_counts": counts,
        "finite_sample_counts": {"baseline": baseline["finite_count"], "candidate": candidate["finite_count"]},
        "invalid_sample_counts": {"baseline": baseline["invalid_count"], "candidate": candidate["invalid_count"]},
        "raw_samples_status": raw_status,
        "sample_validity_status": validity,
        "minimum_samples_required": MIN_RELIABILITY_SAMPLES,
        "baseline_coefficient_of_variation": baseline["cv"],
        "candidate_coefficient_of_variation": candidate["cv"],
        "coefficient_of_variation_threshold": UNSTABLE_CV,
        "outlier_method": "modified_z_score_mad",
        "outlier_threshold": MODIFIED_Z_OUTLIER_THRESHOLD,
        "baseline_outlier_count": baseline["outlier_count"],
        "candidate_outlier_count": candidate["outlier_count"],
        "high_load_per_cpu_threshold": HIGH_LOAD_PER_CPU,
        "host_load_per_effective_cpu": load_per_cpu,
        "host_available_memory_ratio": memory_available_ratio,
        "observed_signals": signals,
        "comparison_status": comparison_status,
        "raw_samples_retained": raw_retained,
    }
