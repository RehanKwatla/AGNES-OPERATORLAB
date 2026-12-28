"""Add onboarding_tour_status to user_settings.

Revision ID: 0003_onboarding_tour
Revises: 0002_candidate_batches
Create Date: 2026-12-28
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_onboarding_tour"
down_revision: Union[str, Sequence[str], None] = "0002_candidate_batches"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_settings",
        sa.Column(
            "onboarding_tour_status",
            sa.String(32),
            nullable=False,
            # Backfill existing accounts as completed so returning users are not
            # shown the first-login tour automatically. Newly registered accounts
            # explicitly set 'pending'.
            server_default="completed",
        ),
    )
    op.create_check_constraint(
        "ck_user_settings_onboarding_tour_status",
        "user_settings",
        "onboarding_tour_status IN ('pending', 'completed', 'dismissed')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_user_settings_onboarding_tour_status", "user_settings", type_="check")
    op.drop_column("user_settings", "onboarding_tour_status")
