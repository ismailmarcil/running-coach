"""Create the user_profile table: the HR max entered by the user (F9).

Written by hand: one small table. It holds user data, so `coach process --rebuild`
never empties it (only activities and laps are derived from data/raw/).

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-09
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "user_profile",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("hr_max", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("id = 1", name="single_row"),  # one runner, one row
    )


def downgrade() -> None:
    op.drop_table("user_profile")
