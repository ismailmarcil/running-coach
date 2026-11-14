"""Move the elevation from the laps to the run (science.md v0.8, §8).

Written by hand. The grade is now measured on the whole run, from the elevation gain
and loss corrected by Garmin (summary JSON), not from the watch's lap values (GPS
altitude, unreliable without a barometer):
- activities: two nullable columns, NULL until `coach process --rebuild` fills them,
  and NULL for good when Garmin has not corrected the elevation;
- laps: ascent_m and descent_m (added by 0002) are dropped, nothing uses them any more.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-14
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Double, not Float: the type SQLAlchemy 2.0 maps `Mapped[float]` to (as in 0001, 0002).
    op.add_column("activities", sa.Column("elevation_gain_m", sa.Double(), nullable=True))
    op.add_column("activities", sa.Column("elevation_loss_m", sa.Double(), nullable=True))
    # batch: Alembic copies the table without the columns, which works on any SQLite version.
    with op.batch_alter_table("laps") as batch:
        batch.drop_column("descent_m")
        batch.drop_column("ascent_m")


def downgrade() -> None:
    # The dropped lap values are not restored: NULL until a rebuild with the former parser.
    op.add_column("laps", sa.Column("ascent_m", sa.Double(), nullable=True))
    op.add_column("laps", sa.Column("descent_m", sa.Double(), nullable=True))
    with op.batch_alter_table("activities") as batch:
        batch.drop_column("elevation_loss_m")
        batch.drop_column("elevation_gain_m")
