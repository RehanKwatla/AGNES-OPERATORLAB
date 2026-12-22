"""Add candidate_batches, candidate_artifacts, and candidate_evaluations.

Revision ID: 0002_candidate_batches
Revises: 0001_initial
Create Date: 2026-12-22
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_candidate_batches"
down_revision: Union[str, Sequence[str], None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = postgresql.UUID(as_uuid=True)
JSON = postgresql.JSONB(astext_type=sa.Text())
TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "candidate_batches",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("experiment_id", UUID, sa.ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_by_user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parent_source_id", UUID, sa.ForeignKey("source_artifacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("parent_source_sha256", sa.String(64), nullable=False),
        sa.Column("operator_code", sa.String(64), nullable=False),
        sa.Column("function_name", sa.String(64), nullable=False),
        sa.Column("prompt_version", sa.String(64), nullable=False),
        sa.Column("model_name", sa.String(128), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("sampling_configuration", JSON, nullable=False),
        sa.Column("requested_candidates", sa.Integer(), nullable=False),
        sa.Column("generated_candidates", sa.Integer(), nullable=False),
        sa.Column("unique_candidates", sa.Integer(), nullable=False),
        sa.Column("failed_candidates", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("fallback_used", sa.Boolean(), nullable=False),
        sa.Column("fallback_reason", sa.Text(), nullable=True),
        sa.Column("winner_candidate_id", UUID, nullable=True),
        sa.Column("rq_job_id", sa.String(64), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", TS, nullable=True),
        sa.Column("finished_at", TS, nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.CheckConstraint(
            "status IN ('queued', 'generating', 'verifying', 'succeeded', 'partial', 'failed')",
            name="ck_candidate_batches_status",
        ),
    )
    op.create_index("ix_candidate_batches_experiment_id", "candidate_batches", ["experiment_id"])
    op.create_index("ix_candidate_batches_requested_by_user_id", "candidate_batches", ["requested_by_user_id"])
    op.create_index("ix_candidate_batches_status", "candidate_batches", ["status"])

    op.create_table(
        "candidate_artifacts",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("batch_id", UUID, sa.ForeignKey("candidate_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("experiment_id", UUID, sa.ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_code", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("normalized_sha256", sa.String(64), nullable=True),
        sa.Column("is_duplicate", sa.Boolean(), nullable=False),
        sa.Column("duplicate_of_candidate_id", UUID, nullable=True),
        sa.Column("generation_status", sa.String(32), nullable=False),
        sa.Column("validation_status", sa.String(32), nullable=False),
        sa.Column("validation_error", sa.Text(), nullable=True),
        sa.Column("model_name", sa.String(128), nullable=False),
        sa.Column("response_id", sa.String(128), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("temperature", sa.Float(), nullable=False),
        sa.Column("top_p", sa.Float(), nullable=False),
        sa.Column("max_tokens", sa.Integer(), nullable=False),
        sa.Column("strategy_note", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.CheckConstraint("generation_status IN ('succeeded', 'failed')", name="ck_candidate_artifacts_generation_status"),
        sa.CheckConstraint(
            "validation_status IN ('valid', 'invalid_syntax', 'invalid_signature', 'empty', 'malformed', 'not_validated')",
            name="ck_candidate_artifacts_validation_status",
        ),
    )
    op.create_index("ix_candidate_artifacts_batch_id", "candidate_artifacts", ["batch_id"])
    op.create_index("ix_candidate_artifacts_experiment_id", "candidate_artifacts", ["experiment_id"])

    op.create_table(
        "candidate_evaluations",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("candidate_id", UUID, sa.ForeignKey("candidate_artifacts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("batch_id", UUID, sa.ForeignKey("candidate_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("execution_status", sa.String(32), nullable=False),
        sa.Column("verification_status", sa.String(32), nullable=False),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("oracle", sa.String(64), nullable=True),
        sa.Column("atol", sa.Float(), nullable=True),
        sa.Column("max_abs_error", sa.Float(), nullable=True),
        sa.Column("max_rel_error", sa.Float(), nullable=True),
        sa.Column("mean_abs_error", sa.Float(), nullable=True),
        sa.Column("baseline_median_seconds", sa.Float(), nullable=True),
        sa.Column("candidate_median_seconds", sa.Float(), nullable=True),
        sa.Column("baseline_min_seconds", sa.Float(), nullable=True),
        sa.Column("candidate_min_seconds", sa.Float(), nullable=True),
        sa.Column("baseline_sample_seconds", JSON, nullable=True),
        sa.Column("candidate_sample_seconds", JSON, nullable=True),
        sa.Column("baseline_peak_tracemalloc_bytes", sa.Integer(), nullable=True),
        sa.Column("candidate_peak_tracemalloc_bytes", sa.Integer(), nullable=True),
        sa.Column("speedup", sa.Float(), nullable=True),
        sa.Column("runtime_improvement_percent", sa.Float(), nullable=True),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column("execution_environment", JSON, nullable=True),
        sa.Column("cases", JSON, nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.CheckConstraint("execution_status IN ('succeeded', 'failed', 'rejected', 'skipped')", name="ck_candidate_evaluations_execution_status"),
        sa.CheckConstraint("verification_status IN ('pass', 'fail', 'error', 'not_run')", name="ck_candidate_evaluations_verification_status"),
        sa.UniqueConstraint("candidate_id", name="uq_candidate_evaluations_candidate_id"),
    )
    op.create_index("ix_candidate_evaluations_batch_id", "candidate_evaluations", ["batch_id"])


def downgrade() -> None:
    op.drop_table("candidate_evaluations")
    op.drop_table("candidate_artifacts")
    op.drop_table("candidate_batches")
