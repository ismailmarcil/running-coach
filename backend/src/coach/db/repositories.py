"""Database queries: the only module that reads or writes rows (the SQL stays in db/).

Functions receive a Session and never commit: the caller decides where a transaction
starts and ends (one transaction per activity in `coach process`).
"""

from sqlalchemy import and_, exists, or_, select
from sqlalchemy.orm import Session

from coach.db.tables import ActivityRow, LapRow
from coach.domain.models import ParsedActivity


def is_processed(session: Session, source: str, external_id: str) -> bool:
    """True if this raw file already gave an activity (checked before reading the file)."""
    query = select(
        exists().where(ActivityRow.source == source, ActivityRow.external_id == external_id)
    )
    return bool(session.scalar(query))


def find_duplicate(session: Session, activity: ParsedActivity, sha256: str) -> ActivityRow | None:
    """The same run already stored under another identity (e.g. arrived from another source).

    Same run = exactly the same file bytes, or same watch and same creation time.
    Without serial number, only the bytes count.
    """
    condition = ActivityRow.sha256 == sha256
    # Guard needed: `device_serial == None` would become `IS NULL` in SQL and match every
    # other file without serial number created at the same time.
    if activity.device_serial is not None:
        same_watch_and_time = and_(
            ActivityRow.device_serial == activity.device_serial,
            ActivityRow.time_created == activity.time_created,
        )
        condition = or_(condition, same_watch_and_time)
    return session.scalars(select(ActivityRow).where(condition)).first()


def insert_activity(
    session: Session,
    source: str,
    external_id: str,
    sha256: str,
    name: str | None,
    activity: ParsedActivity,
) -> ActivityRow:
    """Add an activity and its laps to the session, with its aggregation keys.

    Nothing is written until the caller's transaction commits.
    """
    row = ActivityRow(
        source=source,
        external_id=external_id,
        sha256=sha256,
        device_serial=activity.device_serial,
        time_created=activity.time_created,
        sport=activity.sport,
        sub_sport=activity.sub_sport,
        name=name,
        start_time_utc=activity.start_time_utc,
        start_time_local=activity.start_time_local,
        # Aggregation keys: computed once here, so analyses can GROUP BY without date logic.
        local_date=activity.local_date,
        iso_year=activity.iso_year,
        iso_week=activity.iso_week,
        year=activity.local_date.year,
        month=activity.local_date.month,
        distance_m=activity.distance_m,
        timer_time_s=activity.timer_time_s,
        elapsed_time_s=activity.elapsed_time_s,
        avg_speed_mps=activity.avg_speed_mps,
        avg_hr=activity.avg_hr,
        max_hr=activity.max_hr,
        laps=[
            LapRow(
                lap_index=lap.index,
                start_time_utc=lap.start_time_utc,
                end_time_utc=lap.end_time_utc,
                distance_m=lap.distance_m,
                timer_time_s=lap.timer_time_s,
                elapsed_time_s=lap.elapsed_time_s,
                avg_speed_mps=lap.avg_speed_mps,
                avg_hr=lap.avg_hr,
                max_hr=lap.max_hr,
                trigger=lap.trigger,
            )
            for lap in activity.laps
        ],
    )
    session.add(row)
    return row
