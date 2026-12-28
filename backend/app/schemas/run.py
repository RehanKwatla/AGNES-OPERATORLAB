from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    experiment_id: UUID


class ScalingSweepRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sizes: list[int] = Field(default=[64, 128, 256, 512], min_length=1, max_length=6)


class ScalingSweepPoint(BaseModel):
    size: int
    execution_status: str
    verification_status: str
    max_abs_error: float | None
    baseline_median_seconds: float | None
    candidate_median_seconds: float | None
    baseline_peak_tracemalloc_bytes: int | None
    candidate_peak_tracemalloc_bytes: int | None
    speedup: float | None
    runtime_improvement_percent: float | None


class ScalingSweepResponse(BaseModel):
    experiment_id: UUID
    operator_code: str
    atol: float
    points: list[ScalingSweepPoint]


class RunResponse(BaseModel):
    id: UUID
    experiment_id: UUID
    status: str
    error_code: str | None
    error_message: str | None
    config_snapshot: dict
    execution_environment: dict | None
    baseline_source_id: UUID | None
    candidate_source_id: UUID | None
    rq_job_id: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime


class RunStatusResponse(BaseModel):
    id: UUID
    status: str
    error_code: str | None
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None


class VerificationResponse(BaseModel):
    id: UUID
    run_id: UUID
    oracle: str
    atol: float
    status: str
    max_abs_error: float | None
    max_rel_error: float | None
    mean_abs_error: float | None = None
    execution_status: str | None = None
    cases: list[dict]
    created_at: datetime


class BenchmarkResponse(BaseModel):
    id: UUID
    run_id: UUID
    baseline_kernel_id: str
    candidate_kernel_id: str
    timing_method: str
    memory_method: str
    baseline_sample_seconds: list[float] | None
    candidate_sample_seconds: list[float] | None
    baseline_median_seconds: float | None
    candidate_median_seconds: float | None
    baseline_min_seconds: float | None
    candidate_min_seconds: float | None
    baseline_peak_tracemalloc_bytes: int | None
    candidate_peak_tracemalloc_bytes: int | None
    baseline_peak_rss_bytes: int | None = None
    candidate_peak_rss_bytes: int | None = None
    speedup: float | None
    runtime_improvement_percent: float | None = None
    memory_reduction_percent: float | None = None
    measurement_status: str
    baseline_metadata: dict | None = None
    reliability: dict | None = None
    created_at: datetime


class RunResultsResponse(BaseModel):
    run: RunResponse
    verification: VerificationResponse | None
    benchmark: BenchmarkResponse | None
