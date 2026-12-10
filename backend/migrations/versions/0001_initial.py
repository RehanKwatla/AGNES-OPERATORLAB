"""Initial operatorlab schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-10
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = postgresql.UUID(as_uuid=True)
JSON = postgresql.JSONB(astext_type=sa.Text())
TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_email", "users", ["email"])

    op.create_table(
        "workspaces",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("owner_user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.UniqueConstraint("owner_user_id", "name", name="uq_workspaces_owner_name"),
    )
    op.create_index("ix_workspaces_owner_user_id", "workspaces", ["owner_user_id"])

    op.create_table(
        "user_settings",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(80), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("default_language", sa.String(32), nullable=False),
        sa.Column("default_objective", sa.String(80), nullable=False),
        sa.Column("default_atol", sa.Float(), nullable=False),
        sa.Column("require_verification", sa.Boolean(), nullable=False),
        sa.Column("reduced_motion", sa.Boolean(), nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.UniqueConstraint("user_id", name="uq_user_settings_user_id"),
    )

    op.create_table(
        "operators",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("tag", sa.String(64), nullable=False),
        sa.Column("symbol", sa.String(8), nullable=False),
        sa.Column("complexity", sa.String(64), nullable=False),
        sa.Column("executable", sa.Boolean(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.UniqueConstraint("code", name="uq_operators_code"),
    )
    op.create_index("ix_operators_code", "operators", ["code"])
    op.create_index("ix_operators_category", "operators", ["category"])

    op.create_table(
        "projects",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("workspace_id", UUID, sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.CheckConstraint("status IN ('active', 'archived')", name="ck_projects_status"),
    )
    op.create_index("ix_projects_workspace_id", "projects", ["workspace_id"])
    op.create_index("ix_projects_workspace_status", "projects", ["workspace_id", "status"])

    op.create_table(
        "experiments",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("project_id", UUID, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("operator_id", UUID, sa.ForeignKey("operators.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("language", sa.String(32), nullable=False),
        sa.Column("objective", sa.String(80), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("rows", sa.Integer(), nullable=False),
        sa.Column("cols", sa.Integer(), nullable=False),
        sa.Column("inner_dim", sa.Integer(), nullable=False),
        sa.Column("density", sa.Float(), nullable=True),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("dtype", sa.String(32), nullable=False),
        sa.Column("atol", sa.Float(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.CheckConstraint("status IN ('draft', 'running', 'verified', 'failed')", name="ck_experiments_status"),
        sa.CheckConstraint("rows BETWEEN 1 AND 512", name="ck_experiments_rows"),
        sa.CheckConstraint("cols BETWEEN 1 AND 512", name="ck_experiments_cols"),
        sa.CheckConstraint("inner_dim BETWEEN 1 AND 512", name="ck_experiments_inner_dim"),
        sa.CheckConstraint("atol > 0", name="ck_experiments_atol"),
    )
    op.create_index("ix_experiments_project_id", "experiments", ["project_id"])
    op.create_index("ix_experiments_operator_id", "experiments", ["operator_id"])
    op.create_index("ix_experiments_status", "experiments", ["status"])

    op.create_table(
        "source_artifacts",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("experiment_id", UUID, sa.ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("language", sa.String(32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("origin", sa.String(32), nullable=False),
        sa.Column("model_name", sa.String(128), nullable=True),
        sa.Column("model_metadata", JSON, nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.CheckConstraint("role IN ('baseline', 'suggestion')", name="ck_source_artifacts_role"),
        sa.CheckConstraint("origin IN ('builtin', 'upload', 'editor', 'agnes')", name="ck_source_artifacts_origin"),
    )
    op.create_index("ix_source_artifacts_experiment_id", "source_artifacts", ["experiment_id"])

    op.create_table(
        "runs",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("experiment_id", UUID, sa.ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_by_user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("baseline_source_id", UUID, sa.ForeignKey("source_artifacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("candidate_source_id", UUID, sa.ForeignKey("source_artifacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("config_snapshot", JSON, nullable=False),
        sa.Column("execution_environment", JSON, nullable=True),
        sa.Column("rq_job_id", sa.String(64), nullable=True),
        sa.Column("started_at", TS, nullable=True),
        sa.Column("finished_at", TS, nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.CheckConstraint("status IN ('queued', 'running', 'succeeded', 'failed')", name="ck_runs_status"),
    )
    op.create_index("ix_runs_experiment_id", "runs", ["experiment_id"])
    op.create_index("ix_runs_requested_by_user_id", "runs", ["requested_by_user_id"])
    op.create_index("ix_runs_status", "runs", ["status"])

    op.create_table(
        "verification_results",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("run_id", UUID, sa.ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("oracle", sa.String(64), nullable=False),
        sa.Column("atol", sa.Float(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("max_abs_error", sa.Float(), nullable=True),
        sa.Column("max_rel_error", sa.Float(), nullable=True),
        sa.Column("cases", JSON, nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.CheckConstraint("status IN ('pass', 'fail', 'error')", name="ck_verification_results_status"),
        sa.UniqueConstraint("run_id", name="uq_verification_results_run_id"),
    )

    op.create_table(
        "benchmark_results",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("run_id", UUID, sa.ForeignKey("runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("baseline_kernel_id", sa.String(64), nullable=False),
        sa.Column("candidate_kernel_id", sa.String(64), nullable=False),
        sa.Column("timing_method", sa.String(32), nullable=False),
        sa.Column("memory_method", sa.String(32), nullable=False),
        sa.Column("baseline_sample_seconds", JSON, nullable=False),
        sa.Column("candidate_sample_seconds", JSON, nullable=False),
        sa.Column("baseline_median_seconds", sa.Float(), nullable=False),
        sa.Column("candidate_median_seconds", sa.Float(), nullable=False),
        sa.Column("baseline_min_seconds", sa.Float(), nullable=False),
        sa.Column("candidate_min_seconds", sa.Float(), nullable=False),
        sa.Column("baseline_peak_tracemalloc_bytes", sa.Integer(), nullable=False),
        sa.Column("candidate_peak_tracemalloc_bytes", sa.Integer(), nullable=False),
        sa.Column("speedup", sa.Float(), nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.UniqueConstraint("run_id", name="uq_benchmark_results_run_id"),
    )

    op.create_table(
        "activity_logs",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", UUID, sa.ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True),
        sa.Column("project_id", UUID, sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("experiment_id", UUID, sa.ForeignKey("experiments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("run_id", UUID, sa.ForeignKey("runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("kind", sa.String(64), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_index("ix_activity_logs_user_id", "activity_logs", ["user_id"])
    op.create_index("ix_activity_logs_kind", "activity_logs", ["kind"])
    op.create_index("ix_activity_logs_created_at", "activity_logs", ["created_at"])
    op.create_index("ix_activity_logs_user_created", "activity_logs", ["user_id", "created_at"])


def downgrade() -> None:
    for name in (
        "activity_logs",
        "benchmark_results",
        "verification_results",
        "runs",
        "source_artifacts",
        "experiments",
        "projects",
        "operators",
        "user_settings",
        "workspaces",
        "users",
    ):
        op.drop_table(name)
