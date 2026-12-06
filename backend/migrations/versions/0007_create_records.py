"""Create the records table: the points of each run, as found in the FIT (step 3a).

Written by hand: one table. Derived from data/raw/ like activities and laps: emptied by
`coach process --rebuild` through the cascade, then filled again. Existing activities get
no points until that rebuild, run once by hand.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-06
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "records",
        sa.Column("activity_id", sa.Integer(), nullable=False),
        sa.Column("record_index", sa.Integer(), nullable=False),
        sa.Column("lap_index", sa.Integer(), nullable=True),
        # UTCDateTime in coach.db.tables: a plain DATETIME here (see 0001).
        sa.Column("time_utc", sa.DateTime(), nullable=False),
        sa.Column("timer_segment", sa.Integer(), nullable=False),
        sa.Column("heart_rate", sa.Integer(), nullable=True),
        sa.Column("speed_mps", sa.Double(), nullable=True),
        sa.Column("distance_m", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(["activity_id"], ["activities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("activity_id", "record_index"),
    )


def downgrade() -> None:
    op.drop_table("records")
