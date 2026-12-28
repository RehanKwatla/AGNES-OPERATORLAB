from app.engine.benchmarking.reliability import classify_reliability


def test_benchmark_reliability_classifies_low_dispersion_as_stable():
    result = classify_reliability(
        [1.00, 1.01, 0.99],
        [2.00, 2.01, 1.99],
        {"host_load_average_1m": 1.0, "effective_cpu_count": 4},
        comparison_status="comparable",
    )
    assert result["status"] == "stable"
    assert result["sample_counts"] == {"baseline": 3, "candidate": 3}
    assert result["observed_signals"] == []
    assert result["comparison_status"] == "comparable"
    assert result["raw_samples_retained"] is True


def test_benchmark_reliability_classifies_high_dispersion_and_load_as_noisy():
    result = classify_reliability(
        [1.0, 1.1, 0.9],
        [1.0, 3.0, 1.0],
        {"host_load_average_1m": 12.0, "effective_cpu_count": 4},
    )
    assert result["status"] == "noisy"
    assert "candidate_sample_dispersion_high" in result["observed_signals"]
    assert "host_load_above_effective_cpu_count" in result["observed_signals"]


def test_benchmark_reliability_marks_small_samples_insufficient_not_stable():
    result = classify_reliability([1.0, 1.0], [2.0], {})
    assert result["status"] == "insufficient_data"
    assert result["baseline_coefficient_of_variation"] is not None
    assert result["candidate_coefficient_of_variation"] is None


def test_unavailable_environment_values_are_not_fabricated():
    result = classify_reliability([1.0, 1.0, 1.0], [2.0, 2.0, 2.0], {})
    assert result["status"] == "stable"
    assert result["host_load_per_effective_cpu"] is None
