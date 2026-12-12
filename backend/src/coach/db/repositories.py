"""Database queries: the only module that reads or writes rows (the SQL stays in db/).

Functions receive a Session and never commit: the caller decides where a transaction
starts and ends (one transaction per activity in `coach process`).
"""

from collections.abc import Collection
from datetime import date, datetime

from sqlalchemy import ColumnElement, Exists, and_, delete, exists, or_, select
from sqlalchemy.orm import Session, selectinload

from coach.db.tables import (
    ActivityAnnotationRow,
    ActivityRow,
    AeroAnswerRow,
    LabelRow,
    LapRow,
    RecordRow,
    UserProfileRow,
)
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
    *,
    elevation_gain_m: float | None = None,
    elevation_loss_m: float | None = None,
) -> ActivityRow:
    """Add an activity, its laps and its points to the session, with its aggregation keys.

    The elevation is the one corrected by Garmin, read from the summary JSON by the
    caller; None (the default) means unknown, as for a FIT without a summary.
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
        elevation_gain_m=elevation_gain_m,
        elevation_loss_m=elevation_loss_m,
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
        records=[
            RecordRow(
                record_index=record.index,
                lap_index=record.lap_index,
                time_utc=record.time_utc,
                timer_segment=record.timer_segment,
                heart_rate=record.heart_rate,
                speed_mps=record.speed_mps,
                distance_m=record.distance_m,
            )
            for record in activity.records
        ],
    )
    session.add(row)
    return row


def delete_all_activities(session: Session) -> int:
    """Empty the derived tables (activities, and their laps and points by cascade) before a
    rebuild. One bulk DELETE: the database cascade (ON DELETE CASCADE) removes the rest.

    User data (tables linked by source and external_id) is never touched here.
    Returns the number of activities deleted.
    """
    result = session.execute(delete(ActivityRow))
    return result.rowcount


def list_activities_between(
    session: Session,
    date_from: date,
    date_to: date,
    with_laps: bool = False,
    labels: Collection[str] = (),
    unlabelled: bool = False,
) -> list[ActivityRow]:
    """Activities whose local date is in [date_from, date_to] (both included), newest first.

    By default laps are not loaded: a list only needs the activity totals. with_laps=True
    loads the laps of all the activities in one more query (the EF series needs them).

    Label filter (F10), "or" logic: an activity is kept if it carries at least one of
    `labels`, or if `unlabelled` is true and it carries none. Neither: every activity.
    """
    query = (
        select(ActivityRow)
        .where(ActivityRow.local_date.between(date_from, date_to))
        .order_by(ActivityRow.start_time_utc.desc())
    )
    conditions: list[ColumnElement[bool]] = []
    if labels:
        conditions.append(_has_annotation(ActivityAnnotationRow.label.in_(labels)))
    if unlabelled:
        conditions.append(~_has_annotation())
    if conditions:
        query = query.where(or_(*conditions))
    if with_laps:
        query = query.options(selectinload(ActivityRow.laps))
    return list(session.scalars(query))


def get_activity(session: Session, activity_id: int) -> ActivityRow | None:
    """One activity with its laps, or None if the id is unknown."""
    return session.get(ActivityRow, activity_id, options=[selectinload(ActivityRow.laps)])


def records_by_activity(
    session: Session, activity_ids: Collection[int]
) -> dict[int, list[RecordRow]]:
    """The points of each given activity, in time order (record_index), in one query.

    Every given id is a key, with an empty list when the activity has no point (or does
    not exist): the caller never has to handle a missing key.
    """
    points: dict[int, list[RecordRow]] = {activity_id: [] for activity_id in activity_ids}
    if not points:
        return points  # no query for an empty list
    query = (
        select(RecordRow)
        .where(RecordRow.activity_id.in_(points))
        .order_by(RecordRow.activity_id, RecordRow.record_index)
    )
    for row in session.scalars(query):
        points[row.activity_id].append(row)
    return points


def neighbour_activity_id(
    session: Session, start_time_utc: datetime, activity_id: int, older: bool
) -> int | None:
    """Id of the activity just before (older=True) or just after (older=False) the given
    one, ordered by (start_time_utc, id); None at either end.

    The id only breaks ties between identical starts: it is the insertion order, not time.
    """
    if older:
        condition = or_(
            ActivityRow.start_time_utc < start_time_utc,
            and_(ActivityRow.start_time_utc == start_time_utc, ActivityRow.id < activity_id),
        )
        order = (ActivityRow.start_time_utc.desc(), ActivityRow.id.desc())
    else:
        condition = or_(
            ActivityRow.start_time_utc > start_time_utc,
            and_(ActivityRow.start_time_utc == start_time_utc, ActivityRow.id > activity_id),
        )
        order = (ActivityRow.start_time_utc.asc(), ActivityRow.id.asc())
    query = select(ActivityRow.id).where(condition).order_by(*order).limit(1)
    return session.scalars(query).first()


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


def list_labels(session: Session) -> list[LabelRow]:
    """The label catalogue, in display order."""
    return list(session.scalars(select(LabelRow).order_by(LabelRow.display_order)))


def labels_by_activity(
    session: Session, activity_ids: Collection[int]
) -> dict[int, list[LabelRow]]:
    """Labels set on each of the given activities, in display order.

    One query for any number of activities (the EF series analyses many runs).
    An activity without any label is absent from the result.
    """
    query = (
        select(ActivityRow.id, LabelRow)
        .select_from(ActivityRow)
        .join(
            ActivityAnnotationRow,
            and_(
                ActivityAnnotationRow.source == ActivityRow.source,
                ActivityAnnotationRow.external_id == ActivityRow.external_id,
            ),
        )
        .join(LabelRow, LabelRow.code == ActivityAnnotationRow.label)
        .where(ActivityRow.id.in_(activity_ids))
        .order_by(LabelRow.display_order)
    )
    result: dict[int, list[LabelRow]] = {}
    for activity_id, label in session.execute(query):
        result.setdefault(activity_id, []).append(label)
    return result


def replace_activity_labels(
    session: Session, source: str, external_id: str, codes: Collection[str]
) -> None:
    """Replace every label of a run by `codes` (distinct codes of the catalogue).

    Keyed by (source, external_id), never by id: the labels survive a rebuild.
    """
    session.execute(
        delete(ActivityAnnotationRow).where(
            ActivityAnnotationRow.source == source,
            ActivityAnnotationRow.external_id == external_id,
        )
    )
    session.add_all(
        ActivityAnnotationRow(source=source, external_id=external_id, label=code) for code in codes
    )


def _has_annotation(*criteria: ColumnElement[bool]) -> Exists:
    """EXISTS an annotation of the activity of the outer query (matching `criteria`)."""
    return exists().where(
        ActivityAnnotationRow.source == ActivityRow.source,
        ActivityAnnotationRow.external_id == ActivityRow.external_id,
        *criteria,
    )


def get_aero_answer(session: Session, key: str) -> AeroAnswerRow | None:
    """The cached text of the coach for this fingerprint, or None."""
    return session.get(AeroAnswerRow, key)


def save_aero_answer(
    session: Session,
    key: str,
    prompt_version: str,
    model: str,
    headline: str,
    answer: str,
    created_at: datetime,
) -> None:
    """Store a text of the coach under its fingerprint, replacing any row with that key.

    merge, not add: two requests for the same card may both miss the cache and both
    write; the second one then replaces the first instead of failing on the key.
    """
    session.merge(
        AeroAnswerRow(
            key=key,
            prompt_version=prompt_version,
            model=model,
            headline=headline,
            answer=answer,
            created_at=created_at,
        )
    )
