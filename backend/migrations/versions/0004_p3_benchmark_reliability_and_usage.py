"""Add advisory benchmark metadata and batch provider request usage.

Revision ID: 0004_p3_telemetry
Revises: 0003_onboarding_tour
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_p3_telemetry"
down_revision: Union[str, Sequence[str], None] = "0003_onboarding_tour"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("benchmark_results", sa.Column("baseline_metadata", postgresql.JSONB(), nullable=True))
    op.add_column("benchmark_results", sa.Column("reliability", postgresql.JSONB(), nullable=True))
    op.create_table(
        "provider_request_usage",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_index", sa.Integer(), nullable=False),
        sa.Column("provider_name", sa.String(length=128), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("response_id", sa.String(length=128), nullable=True),
        sa.Column("candidate_ids", postgresql.JSONB(), nullable=False),
        sa.Column("request_status", sa.String(length=16), nullable=False),
        sa.Column("usage_status", sa.String(length=32), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("cached_tokens", sa.Integer(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("request_status IN ('succeeded', 'failed')", name="request_status"),
        sa.CheckConstraint("usage_status IN ('reported', 'partial', 'usage_unavailable')", name="usage_status"),
        sa.CheckConstraint("input_tokens IS NULL OR input_tokens >= 0", name="input_tokens_nonnegative"),
        sa.CheckConstraint("output_tokens IS NULL OR output_tokens >= 0", name="output_tokens_nonnegative"),
        sa.CheckConstraint("total_tokens IS NULL OR total_tokens >= 0", name="total_tokens_nonnegative"),
        sa.CheckConstraint("cached_tokens IS NULL OR cached_tokens >= 0", name="cached_tokens_nonnegative"),
        sa.ForeignKeyConstraint(["batch_id"], ["candidate_batches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_id", "request_index", name="uq_provider_request_usage_batch_index"),
    )
    op.create_index("ix_provider_request_usage_batch_id", "provider_request_usage", ["batch_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_provider_request_usage_batch_id", table_name="provider_request_usage")
    op.drop_table("provider_request_usage")
    op.drop_column("benchmark_results", "reliability")
    op.drop_column("benchmark_results", "baseline_metadata")
