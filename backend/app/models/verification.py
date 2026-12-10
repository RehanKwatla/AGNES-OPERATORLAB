from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utcnow


class VerificationResult(Base):
    __tablename__ = "verification_results"
    __table_args__ = (CheckConstraint("status IN ('pass', 'fail', 'error')", name="status"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), unique=True, index=True)
    oracle: Mapped[str] = mapped_column(String(64))
    atol: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16))
    max_abs_error: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_rel_error: Mapped[float | None] = mapped_column(Float, nullable=True)
    cases: Mapped[list] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
