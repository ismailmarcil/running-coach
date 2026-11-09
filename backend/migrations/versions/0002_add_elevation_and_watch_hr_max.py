"""Add lap elevation (ascent, descent) and the watch HR max of each activity (F9).

Written by hand: three nullable columns. Existing rows get NULL ("unknown") until
`coach process --rebuild` fills them from the raw FIT files.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-09
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # SQLite can add a nullable column in place (ALTER TABLE ... ADD COLUMN).
    # Double, not Float: the type SQLAlchemy 2.0 maps `Mapped[float]` to (as in 0001).
    op.add_column("activities", sa.Column("watch_hr_max", sa.Integer(), nullable=True))
    op.add_column("laps", sa.Column("ascent_m", sa.Double(), nullable=True))
    op.add_column("laps", sa.Column("descent_m", sa.Double(), nullable=True))


def downgrade() -> None:
    # batch: Alembic copies the table without the columns, which works on any SQLite version.
    with op.batch_alter_table("laps") as batch:
        batch.drop_column("descent_m")
        batch.drop_column("ascent_m")
    with op.batch_alter_table("activities") as batch:
        batch.drop_column("watch_hr_max")
