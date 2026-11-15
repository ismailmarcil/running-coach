"""Create the aero_answers table: the cache of the coach's texts (Aero).

Written by hand: one small table. Not derived from data/raw/, so `coach process
--rebuild` never empties it.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-15
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "aero_answers",
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("prompt_version", sa.String(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("headline", sa.String(), nullable=False),
        sa.Column("answer", sa.String(), nullable=False),
        # UTCDateTime in coach.db.tables: a plain DATETIME here (see 0001).
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )


def downgrade() -> None:
    op.drop_table("aero_answers")
