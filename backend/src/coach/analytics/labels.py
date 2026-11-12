"""Run labels (F10): the catalogue, and the labels the user sets on a run.

Shared by the API now, and later by the coach. The caller provides the Session and owns
the transaction. The labels are stored by (source, external_id): they survive a rebuild.
"""

from collections.abc import Collection

from sqlalchemy.orm import Session

from coach.analytics.models import ActivityLabels, Label
from coach.db import repositories
from coach.domain.models import LabelFamily


class UnknownLabelError(ValueError):
    """A label code that is not in the catalogue."""

    def __init__(self, codes: Collection[str]) -> None:
        super().__init__(f"Unknown label codes: {', '.join(sorted(codes))}")
        self.codes = sorted(codes)


def list_labels(session: Session) -> list[Label]:
    """The label catalogue, in display order."""
    return [
        Label(code=row.code, family=LabelFamily(row.family), display_order=row.display_order)
        for row in repositories.list_labels(session)
    ]


def set_activity_labels(
    session: Session, activity_id: int, codes: Collection[str]
) -> ActivityLabels | None:
    """Replace every label of a run by `codes`; returns the labels now set, in display order.

    None if the id is unknown. Raises UnknownLabelError if a code is not in the catalogue
    (nothing is changed then). A code given twice is set once.
    """
    row = repositories.get_activity(session, activity_id)
    if row is None:
        return None
    display_order = {label.code: label.display_order for label in repositories.list_labels(session)}
    unknown = set(codes) - display_order.keys()
    if unknown:
        raise UnknownLabelError(unknown)
    chosen = sorted(set(codes), key=lambda code: display_order[code])
    repositories.replace_activity_labels(session, row.source, row.external_id, chosen)
    return ActivityLabels(labels=chosen)
