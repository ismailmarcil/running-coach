"""Process step: turn the raw zone into database rows (raw/ -> parse_fit -> SQLite).

The database is a derived view: rebuilding it from raw/ gives the same content.
"""

import hashlib
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.db import repositories
from coach.parsing.errors import FitParseError
from coach.parsing.fit_parser import parse_fit
from coach.storage.raw_store import RawStore


@dataclass(frozen=True)
class ProcessReport:
    """Outcome of one `coach process`. Files are labelled "<source>/<external_id>"."""

    deleted: int  # activities removed before processing: rebuild only, else 0
    processed: int
    already_present: int
    duplicates: tuple[tuple[str, str], ...]  # (file, activity it duplicates)
    failed: tuple[tuple[str, str], ...]  # (file, reason): unreadable, not a run...


def process(store: RawStore, engine: Engine, rebuild: bool = False) -> ProcessReport:
    """Insert every raw FIT not yet in the database. One transaction per file.

    With `rebuild`, the derived tables are emptied first, so every raw file is parsed again
    (how runs already stored get the fields added by a new version of the parser).
    User data is kept: it is linked by (source, external_id) and reattaches by itself.
    """
    deleted = 0
    if rebuild:
        # Own transaction: if processing stops halfway, running the rebuild again finishes it.
        with Session(engine) as session, session.begin():
            deleted = repositories.delete_all_activities(session)

    processed = 0
    already_present = 0
    duplicates: list[tuple[str, str]] = []
    failed: list[tuple[str, str]] = []

    for source, external_id in store.list_fit_files():
        label = f"{source}/{external_id}"
        # COMMIT when the block ends normally (including `continue`), ROLLBACK on an exception:
        # an activity is never stored without all its laps.
        with Session(engine) as session, session.begin():
            if repositories.is_processed(session, source, external_id):
                already_present += 1
                continue

            data = store.read_fit(source, external_id)
            try:
                activity = parse_fit(data)
            except FitParseError as e:  # NotRunningError included
                failed.append((label, str(e)))
                continue

            sha256 = hashlib.sha256(data).hexdigest()
            duplicate = repositories.find_duplicate(session, activity, sha256)
            if duplicate is not None:
                duplicates.append((label, f"{duplicate.source}/{duplicate.external_id}"))
                continue

            summary = store.read_summary(source, external_id) or {}
            name = summary.get("activityName")  # title given in Garmin Connect, if any
            gain, loss = corrected_elevation(summary)
            repositories.insert_activity(
                session,
                source,
                external_id,
                sha256,
                name,
                activity,
                elevation_gain_m=gain,
                elevation_loss_m=loss,
            )
            processed += 1

    return ProcessReport(deleted, processed, already_present, tuple(duplicates), tuple(failed))


def corrected_elevation(summary: dict[str, Any]) -> tuple[float | None, float | None]:
    """Elevation gain and loss of the run from the Garmin summary (science.md §8.1).

    Kept only when Garmin corrected them from a terrain model (isElevationCorrected):
    the watch's own values come from GPS altitude on a watch without a barometer, and
    are mostly noise. Both or neither: (None, None) means an unknown grade, never 0.
    """
    gain = summary.get("elevationGain")
    loss = summary.get("elevationLoss")
    if summary.get("isElevationCorrected") is not True or gain is None or loss is None:
        return None, None
    return float(gain), float(loss)
