from typing import Literal

from pydantic import BaseModel, Field


class SampleStats(BaseModel):
    samples: list[float]
    warmup_excluded: int
    count: int
    median: float | None
    mean: float | None
    stdev: float | None
    minimum: float | None
    maximum: float | None
    unstable: bool
    device: Literal["cpu"] = "cpu"


class MemoryStats(BaseModel):
    peak_rss_bytes: int | None
    peak_rss_meaning: str = "process resident set size, not a GPU measurement"
    peak_tracemalloc_bytes: int | None
    tracemalloc_meaning: str = "tracemalloc peak of the Python allocator inside the worker, not resident set size"


class OutputMeta(BaseModel):
    shape: list[int] | None
    dtype: str | None
    nbytes: int | None


class CaseReport(BaseModel):
    name: str
    execution_status: Literal["succeeded", "failed", "rejected"]
    verification_status: Literal["pass", "fail", "error", "not_run"]
    max_absolute_error: float | None
    max_relative_error: float | None
    mean_absolute_error: float | None
    shape_ok: bool
    dtype_ok: bool
    has_nan: bool
    has_inf: bool
    reference_has_nan: bool = False
    reference_has_inf: bool = False
    exit_code: int | None
    stdout: str
    stderr: str
    baseline: SampleStats | None
    candidate: SampleStats | None
    baseline_memory: MemoryStats | None
    candidate_memory: MemoryStats | None
    baseline_output: OutputMeta | None
    candidate_output: OutputMeta | None
    candidate_output_preview: list[list[float | None]] | None = None
    speedup: float | None
    runtime_improvement_percent: float | None
    input_sha256: str
    resource_limits: dict[str, str] = Field(default_factory=dict)
    measurement_method: str = "host_wall_process"
    measurement_verified: bool = False
    measurement_status: Literal[
        "UNVERIFIED", "MEASUREMENT_PENDING", "MEASUREMENT_VERIFIED", "MEASUREMENT_FAILED"
    ] = "UNVERIFIED"
    trusted_resource_usage: dict[str, list[dict[str, float | int]]] = Field(default_factory=dict)
    reference_measurement_record_sha256: str | None = None
    baseline_measurement_record_sha256: str | None = None
    candidate_measurement_record_sha256: str | None = None


class RunReport(BaseModel):
    run_id: str
    operator: str
    execution_status: Literal["succeeded", "failed", "rejected"]
    verification_status: Literal["pass", "fail", "error", "not_run"]
    rejection_reason: str | None = None
    configuration: dict
    cases: list[CaseReport] = Field(default_factory=list)
    max_absolute_error: float | None
    max_relative_error: float | None
    mean_absolute_error: float | None
    baseline_runtime: SampleStats | None
    candidate_runtime: SampleStats | None
    speedup: float | None
    runtime_improvement_percent: float | None
    environment: dict
    device: Literal["cpu"] = "cpu"
    baseline_source_sha256: str | None
    candidate_source_sha256: str | None
