"""Persisted benchmark provenance checks used before exposing performance data."""
import re

TRUSTED_TIMING_METHOD = "host_wall_process"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def has_trusted_case_measurements(cases: object) -> bool:
    """Return true only for complete case records created by the trusted host timer."""
    if not isinstance(cases, list) or not cases:
        return False
    for case in cases:
        if not isinstance(case, dict):
            return False
        if case.get("measurement_method") != TRUSTED_TIMING_METHOD or case.get("measurement_verified") is not True:
            return False
        if case.get("measurement_status") != "MEASUREMENT_VERIFIED":
            return False
        for key in (
            "reference_measurement_record_sha256",
            "baseline_measurement_record_sha256",
            "candidate_measurement_record_sha256",
        ):
            digest = case.get(key)
            if not isinstance(digest, str) or _SHA256.fullmatch(digest) is None:
                return False
    return True


def has_trusted_run_measurement(timing_method: object, cases: object, environment: object) -> bool:
    """Preserve the closed built-in executor while rejecting legacy user-code timings."""
    if timing_method == TRUSTED_TIMING_METHOD:
        return has_trusted_case_measurements(cases)
    return (
        timing_method == "perf_counter"
        and isinstance(environment, dict)
        and environment.get("user_source_executed") is False
    )
