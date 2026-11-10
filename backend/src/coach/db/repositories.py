"""Database queries: the only module that reads or writes rows (the SQL stays in db/).

Functions receive a Session and never commit: the caller decides where a transaction
starts and ends (one transaction per activity in `coach process`).
"""

from datetime import date

from sqlalchemy import and_, delete, exists, or_, select
from sqlalchemy.orm import Session, selectinload

from coach.db.tables import ActivityRow, LapRow, UserProfileRow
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
        watch_hr_max=activity.watch_hr_max,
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
                ascent_m=lap.ascent_m,
                descent_m=lap.descent_m,
            )
            for lap in activity.laps
        ],
    )
    session.add(row)
    return row


def delete_all_activities(session: Session) -> int:
    """Empty the derived tables (activities, and their laps by cascade) before a rebuild.

    User data (tables linked by source and external_id) is never touched here.
    Returns the number of activities deleted.
    """
    result = session.execute(delete(ActivityRow))
    return result.rowcount


def list_activities_between(
    session: Session, date_from: date, date_to: date, with_laps: bool = False
) -> list[ActivityRow]:
    """Activities whose local date is in [date_from, date_to] (both included), newest first.

    By default laps are not loaded: a list only needs the activity totals. with_laps=True
    loads the laps of all the activities in one more query (the EF series needs them).
    """
    query = (
        select(ActivityRow)
        .where(ActivityRow.local_date.between(date_from, date_to))
        .order_by(ActivityRow.start_time_utc.desc())
    )
    if with_laps:
        query = query.options(selectinload(ActivityRow.laps))
    return list(session.scalars(query))


def get_activity(session: Session, activity_id: int) -> ActivityRow | None:
    """One activity with its laps, or None if the id is unknown."""
    return session.get(ActivityRow, activity_id, options=[selectinload(ActivityRow.laps)])


PROFILE_ID = 1  # user_profile has a single row (one runner)


def get_entered_hr_max(session: Session) -> int | None:
    """HR max entered by the user, or None if never entered (or cleared)."""
    row = session.get(UserProfileRow, PROFILE_ID)
    return None if row is None else row.hr_max


def set_entered_hr_max(session: Session, hr_max: int | None) -> None:
    """Store the entered HR max (None clears it), creating the profile row if needed."""
    row = session.get(UserProfileRow, PROFILE_ID)
    if row is None:
        session.add(UserProfileRow(id=PROFILE_ID, hr_max=hr_max))
    else:
        row.hr_max = hr_max  # tracked by the Session: written at commit


def latest_watch_hr_max(session: Session) -> tuple[int, date] | None:
    """HR max set in the watch for the most recent run that has one, with its local date."""
    query = (
        select(ActivityRow.watch_hr_max, ActivityRow.local_date)
        .where(ActivityRow.watch_hr_max.is_not(None))
        .order_by(ActivityRow.start_time_utc.desc())
        .limit(1)
    )
    row = session.execute(query).first()
    return None if row is None else (row.watch_hr_max, row.local_date)
