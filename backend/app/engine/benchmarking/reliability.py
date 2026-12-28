"""Advisory benchmark reliability signals; they never change trust or correctness."""
from app.engine.benchmarking.statistics import MIN_RELIABILITY_SAMPLES, UNSTABLE_CV, coefficient_of_variation

HIGH_LOAD_PER_CPU = 1.0


def classify_reliability(
    baseline_samples: list[float],
    candidate_samples: list[float],
    environment: dict,
    *,
    comparison_status: str = "unknown",
) -> dict:
    baseline_cv = coefficient_of_variation(baseline_samples)
    candidate_cv = coefficient_of_variation(candidate_samples)
    counts = {"baseline": len(baseline_samples), "candidate": len(candidate_samples)}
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

    if baseline_cv is not None and len(baseline_samples) >= MIN_RELIABILITY_SAMPLES and baseline_cv > UNSTABLE_CV:
        signals.append("baseline_sample_dispersion_high")
    if candidate_cv is not None and len(candidate_samples) >= MIN_RELIABILITY_SAMPLES and candidate_cv > UNSTABLE_CV:
        signals.append("candidate_sample_dispersion_high")

    enough_samples = all(count >= MIN_RELIABILITY_SAMPLES for count in counts.values())
    if signals:
        status = "noisy"
    elif not enough_samples:
        status = "insufficient_data"
    else:
        status = "stable"

    return {
        "status": status,
        "sample_counts": counts,
        "minimum_samples_required": MIN_RELIABILITY_SAMPLES,
        "baseline_coefficient_of_variation": baseline_cv,
        "candidate_coefficient_of_variation": candidate_cv,
        "coefficient_of_variation_threshold": UNSTABLE_CV,
        "high_load_per_cpu_threshold": HIGH_LOAD_PER_CPU,
        "host_load_per_effective_cpu": load_per_cpu,
        "host_available_memory_ratio": memory_available_ratio,
        "observed_signals": signals,
        "comparison_status": comparison_status,
        "raw_samples_retained": True,
    }
