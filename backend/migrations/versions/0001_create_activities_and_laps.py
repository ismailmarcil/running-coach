"""Create the activities and laps tables.

Generated with `alembic revision --autogenerate`, then reviewed by hand.

Revision ID: 0001
Revises:
Create Date: 2026-10-25
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None  # first migration
branch_labels: str | None = None
depends_on: str | None = None

# UTCDateTime columns are plain DATETIME in SQLite: the UTC conversion happens in Python
# (coach.db.tables). A migration never imports application code, which may change later.


def upgrade() -> None:
    op.create_table(
        "activities",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("external_id", sa.String(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=False),
        sa.Column("device_serial", sa.Integer(), nullable=True),
        sa.Column("time_created", sa.DateTime(), nullable=False),
        sa.Column("sport", sa.String(), nullable=False),
        sa.Column("sub_sport", sa.String(), nullable=True),
        sa.Column("name", sa.String(), nullable=True),
        sa.Column("start_time_utc", sa.DateTime(), nullable=False),
        sa.Column("start_time_local", sa.DateTime(), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("iso_year", sa.Integer(), nullable=False),
        sa.Column("iso_week", sa.Integer(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("distance_m", sa.Double(), nullable=False),
        sa.Column("timer_time_s", sa.Double(), nullable=False),
        sa.Column("elapsed_time_s", sa.Double(), nullable=False),
        sa.Column("avg_speed_mps", sa.Double(), nullable=True),
        sa.Column("avg_hr", sa.Integer(), nullable=True),
        sa.Column("max_hr", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sha256"),
        sa.UniqueConstraint("source", "external_id"),
    )
    op.create_index("ix_activities_local_date", "activities", ["local_date"])

    op.create_table(
        "laps",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("activity_id", sa.Integer(), nullable=False),
        sa.Column("lap_index", sa.Integer(), nullable=False),
        sa.Column("start_time_utc", sa.DateTime(), nullable=False),
        sa.Column("end_time_utc", sa.DateTime(), nullable=False),
        sa.Column("distance_m", sa.Double(), nullable=False),
        sa.Column("timer_time_s", sa.Double(), nullable=False),
        sa.Column("elapsed_time_s", sa.Double(), nullable=False),
        sa.Column("avg_speed_mps", sa.Double(), nullable=True),
        sa.Column("avg_hr", sa.Integer(), nullable=True),
        sa.Column("max_hr", sa.Integer(), nullable=True),
        sa.Column("trigger", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(["activity_id"], ["activities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("activity_id", "lap_index"),
    )


def downgrade() -> None:
    op.drop_table("laps")
    op.drop_index("ix_activities_local_date", table_name="activities")
    op.drop_table("activities")
