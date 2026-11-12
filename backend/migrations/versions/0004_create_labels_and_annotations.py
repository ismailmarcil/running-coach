"""Create the run labels (F10): the catalogue and the labels set on each run.

Written by hand. Both tables are kept by `coach process --rebuild`:
- labels: the catalogue, filled here with the 15 labels of science.md §4;
- activity_annotations: user data, one row per label set on a run, linked to
  activities by (source, external_id), never by id (ids change after a rebuild).

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-12
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | None = None
depends_on: str | None = None

# science.md §4, in display order. The families are fixed in the code (LabelFamily).
CATALOGUE = [
    ("easy", "aerobic"),
    ("recovery", "aerobic"),
    ("long", "aerobic"),
    ("tempo", "non_aerobic"),
    ("intervals", "non_aerobic"),
    ("hills", "non_aerobic"),
    ("fartlek", "non_aerobic"),
    ("progression", "non_aerobic"),
    ("race_pace", "non_aerobic"),
    ("race", "non_aerobic"),
    ("trail", "context"),
    ("track", "context"),
    ("treadmill", "context"),
    ("strides", "context"),
    ("commute", "context"),
]


def upgrade() -> None:
    labels = op.create_table(
        "labels",
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("family", sa.String(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("code"),
    )
    op.create_table(
        "activity_annotations",
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("external_id", sa.String(), nullable=False),
        sa.Column("label", sa.String(), nullable=False),
        # No foreign key to activities: the run may be missing during a rebuild.
        sa.ForeignKeyConstraint(["label"], ["labels.code"]),
        sa.PrimaryKeyConstraint("source", "external_id", "label"),
    )
    # create_table returns the table: bulk_insert needs it to know the columns.
    op.bulk_insert(
        labels,
        [
            {"code": code, "family": family, "display_order": order}
            for order, (code, family) in enumerate(CATALOGUE, start=1)
        ],
    )


def downgrade() -> None:
    op.drop_table("activity_annotations")  # first: it points to labels
    op.drop_table("labels")
