from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utcnow


class CandidateBatch(Base):
    __tablename__ = "candidate_batches"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'generating', 'verifying', 'succeeded', 'partial', 'failed')",
            name="status",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    experiment_id: Mapped[UUID] = mapped_column(ForeignKey("experiments.id", ondelete="CASCADE"), index=True)
    requested_by_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    parent_source_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("source_artifacts.id", ondelete="SET NULL"), nullable=True
    )
    parent_source_sha256: Mapped[str] = mapped_column(String(64))
    operator_code: Mapped[str] = mapped_column(String(64), default="sparse-gemm")
    function_name: Mapped[str] = mapped_column(String(64), default="sparse_gemm")
    prompt_version: Mapped[str] = mapped_column(String(64))
    model_name: Mapped[str] = mapped_column(String(128))
    instructions: Mapped[str] = mapped_column(Text, default="")
    sampling_configuration: Mapped[dict] = mapped_column(JSONB)
    requested_candidates: Mapped[int] = mapped_column(Integer, default=5)
    generated_candidates: Mapped[int] = mapped_column(Integer, default=0)
    unique_candidates: Mapped[int] = mapped_column(Integer, default=0)
    failed_candidates: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False)
    fallback_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    winner_candidate_id: Mapped[UUID | None] = mapped_column(nullable=True)
    rq_job_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class CandidateArtifact(Base):
    __tablename__ = "candidate_artifacts"
    __table_args__ = (
        CheckConstraint("generation_status IN ('succeeded', 'failed')", name="generation_status"),
        CheckConstraint(
            "validation_status IN ('valid', 'invalid_syntax', 'invalid_signature', 'empty', 'malformed', 'not_validated')",
            name="validation_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("candidate_batches.id", ondelete="CASCADE"), index=True)
    experiment_id: Mapped[UUID] = mapped_column(ForeignKey("experiments.id", ondelete="CASCADE"), index=True)
    source_code: Mapped[str] = mapped_column(Text, default="")
    content_sha256: Mapped[str] = mapped_column(String(64), default="")
    normalized_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)
    duplicate_of_candidate_id: Mapped[UUID | None] = mapped_column(nullable=True)
    generation_status: Mapped[str] = mapped_column(String(32))
    validation_status: Mapped[str] = mapped_column(String(32))
    validation_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_name: Mapped[str] = mapped_column(String(128))
    response_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    temperature: Mapped[float] = mapped_column(Float)
    top_p: Mapped[float] = mapped_column(Float)
    max_tokens: Mapped[int] = mapped_column(Integer)
    strategy_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CandidateEvaluation(Base):
    __tablename__ = "candidate_evaluations"
    __table_args__ = (
        CheckConstraint("execution_status IN ('succeeded', 'failed', 'rejected', 'skipped')", name="execution_status"),
        CheckConstraint("verification_status IN ('pass', 'fail', 'error', 'not_run')", name="verification_status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    candidate_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_artifacts.id", ondelete="CASCADE"), unique=True, index=True
    )
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("candidate_batches.id", ondelete="CASCADE"), index=True)
    execution_status: Mapped[str] = mapped_column(String(32))
    verification_status: Mapped[str] = mapped_column(String(32))
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    oracle: Mapped[str | None] = mapped_column(String(64), nullable=True)
    atol: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_abs_error: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_rel_error: Mapped[float | None] = mapped_column(Float, nullable=True)
    mean_abs_error: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_median_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    candidate_median_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_min_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    candidate_min_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_sample_seconds: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    candidate_sample_seconds: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    baseline_peak_tracemalloc_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    candidate_peak_tracemalloc_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    speedup: Mapped[float | None] = mapped_column(Float, nullable=True)
    runtime_improvement_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    execution_environment: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    cases: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProviderRequestUsage(Base):
    """One durable row per provider request represented by an actual provider response/error."""
    __tablename__ = "provider_request_usage"
    __table_args__ = (
        UniqueConstraint("batch_id", "request_index", name="uq_provider_request_usage_batch_index"),
        CheckConstraint("request_status IN ('succeeded', 'failed')", name="request_status"),
        CheckConstraint("usage_status IN ('reported', 'partial', 'usage_unavailable')", name="usage_status"),
        CheckConstraint("input_tokens IS NULL OR input_tokens >= 0", name="input_tokens_nonnegative"),
        CheckConstraint("output_tokens IS NULL OR output_tokens >= 0", name="output_tokens_nonnegative"),
        CheckConstraint("total_tokens IS NULL OR total_tokens >= 0", name="total_tokens_nonnegative"),
        CheckConstraint("cached_tokens IS NULL OR cached_tokens >= 0", name="cached_tokens_nonnegative"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    batch_id: Mapped[UUID] = mapped_column(ForeignKey("candidate_batches.id", ondelete="CASCADE"), index=True)
    request_index: Mapped[int] = mapped_column(Integer)
    provider_name: Mapped[str] = mapped_column(String(128))
    model_name: Mapped[str] = mapped_column(String(128))
    response_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    candidate_ids: Mapped[list] = mapped_column(JSONB, default=list)
    request_status: Mapped[str] = mapped_column(String(16))
    usage_status: Mapped[str] = mapped_column(String(32))
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cached_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retry_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
