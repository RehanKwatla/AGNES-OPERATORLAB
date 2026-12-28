import math

import pytest

from app.engine.benchmarking.reliability import classify_reliability
from app.engine.benchmarking.statistics import coefficient_of_variation, summarize


def test_benchmark_reliability_classifies_low_dispersion_as_stable():
    result = classify_reliability(
        [1.00, 1.01, 0.99], [2.00, 2.01, 1.99],
        {"host_load_average_1m": 1.0, "effective_cpu_count": 4},
        comparison_status="comparable",
    )
    assert result["status"] == "stable"
    assert result["sample_counts"] == {"baseline": 3, "candidate": 3}
    assert result["observed_signals"] == []
    assert result["comparison_status"] == "comparable"
    assert result["raw_samples_retained"] is True
    assert result["raw_samples_status"] == "populated"
    assert result["sample_validity_status"] == "valid"


def test_isolated_80_percent_spike_is_noisy_even_when_cv_is_below_threshold():
    result = classify_reliability([1.0] * 5, [1.0, 1.0, 1.0, 1.0, 1.8], {})
    assert result["candidate_coefficient_of_variation"] < result["coefficient_of_variation_threshold"]
    assert result["candidate_outlier_count"] == 1
    assert "candidate_outliers_detected" in result["observed_signals"]
    assert result["status"] == "noisy"


def test_repeated_outliers_are_counted_by_robust_mad_screen():
    result = classify_reliability([1.0] * 5, [1.0, 1.0, 1.8, 1.9, 1.0], {})
    assert result["candidate_outlier_count"] == 2
    assert result["status"] == "noisy"


def test_high_variance_is_noisy_even_without_single_outlier():
    result = classify_reliability([1.0] * 5, [0.1, 1.9, 0.1, 1.9, 1.0], {})
    assert result["candidate_coefficient_of_variation"] > 0.5
    assert "candidate_sample_dispersion_high" in result["observed_signals"]
    assert result["status"] == "noisy"


def test_insufficient_samples_are_not_called_stable():
    result = classify_reliability([1.0, 1.0], [2.0], {})
    assert result["status"] == "insufficient_data"
    assert result["baseline_coefficient_of_variation"] is not None
    assert result["candidate_coefficient_of_variation"] is None
    assert result["candidate_outlier_count"] is None


def test_high_dispersion_and_environmental_load_are_noisy():
    result = classify_reliability(
        [1.0, 1.1, 0.9], [1.0, 3.0, 1.0],
        {"host_load_average_1m": 12.0, "effective_cpu_count": 4},
    )
    assert result["status"] == "noisy"
    assert "candidate_sample_dispersion_high" in result["observed_signals"]
    assert "host_load_above_effective_cpu_count" in result["observed_signals"]


@pytest.mark.parametrize(
    ("baseline", "candidate", "raw_status", "retained"),
    [
        ([], [], "empty", False),
        (None, [1.0, 1.0, 1.0], "partial", False),
        (None, None, "missing", False),
        ([1.0], [1.0, 1.0, 1.0], "populated", True),
        ([], [1.0, 1.0, 1.0], "partial", False),
    ],
)
def test_raw_samples_retained_reflects_actual_presence(baseline, candidate, raw_status, retained):
    result = classify_reliability(baseline, candidate, {})
    assert result["raw_samples_retained"] is retained
    assert result["raw_samples_status"] == raw_status


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_non_finite_samples_invalidate_statistics_without_disappearing(bad):
    result = classify_reliability([1.0, bad, 1.0], [2.0, 2.0, 2.0], {})
    assert result["sample_counts"]["baseline"] == 3
    assert result["finite_sample_counts"]["baseline"] == 2
    assert result["invalid_sample_counts"]["baseline"] == 1
    assert result["baseline_coefficient_of_variation"] is None
    assert result["sample_validity_status"] == "invalid"
    assert "baseline_samples_non_finite_or_invalid" in result["observed_signals"]
    assert result["status"] == "noisy"


def test_mixed_finite_and_non_finite_samples_do_not_publish_partial_dispersion():
    result = classify_reliability([1.0, math.nan, math.inf, -math.inf], [2.0, 2.0, 2.0], {})
    assert result["sample_counts"]["baseline"] == 4
    assert result["finite_sample_counts"]["baseline"] == 1
    assert result["invalid_sample_counts"]["baseline"] == 3
    assert result["baseline_coefficient_of_variation"] is None


def test_coefficient_of_variation_does_not_filter_invalid_values():
    assert coefficient_of_variation([1.0, math.nan, 1.0]) is None
    assert coefficient_of_variation([1.0, math.inf, 1.0]) is None


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_raw_benchmark_summary_rejects_non_finite_samples(bad):
    with pytest.raises(ValueError, match="must all be finite"):
        summarize([1.0, bad, 1.0], warmup_excluded=0)


def test_unavailable_environment_values_are_not_fabricated():
    result = classify_reliability([1.0, 1.0, 1.0], [2.0, 2.0, 2.0], {})
    assert result["status"] == "stable"
    assert result["host_load_per_effective_cpu"] is None
    assert result["host_available_memory_ratio"] is None
