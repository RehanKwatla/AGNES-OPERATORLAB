from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utcnow


class BenchmarkResult(Base):
    __tablename__ = "benchmark_results"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), unique=True, index=True)
    baseline_kernel_id: Mapped[str] = mapped_column(String(64))
    candidate_kernel_id: Mapped[str] = mapped_column(String(64))
    timing_method: Mapped[str] = mapped_column(String(32))
    memory_method: Mapped[str] = mapped_column(String(32))
    baseline_sample_seconds: Mapped[list] = mapped_column(JSONB)
    candidate_sample_seconds: Mapped[list] = mapped_column(JSONB)
    baseline_median_seconds: Mapped[float] = mapped_column(Float)
    candidate_median_seconds: Mapped[float] = mapped_column(Float)
    baseline_min_seconds: Mapped[float] = mapped_column(Float)
    candidate_min_seconds: Mapped[float] = mapped_column(Float)
    baseline_peak_tracemalloc_bytes: Mapped[int] = mapped_column(Integer)
    candidate_peak_tracemalloc_bytes: Mapped[int] = mapped_column(Integer)
    baseline_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    reliability: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    speedup: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
