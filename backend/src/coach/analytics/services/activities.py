"""Activity card, per-lap detail (F4) and weekly summary (F5): database rows -> read models.

Shared by the API and, later, the coach. The caller provides the Session.
"""

from collections.abc import Collection
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from coach.analytics.models import (
    ActivityCard,
    ActivityDetail,
    ActivityNeighbour,
    LapSummary,
    NeighbourDirection,
    WeekList,
    WeekSummary,
)
from coach.analytics.science.common.pace import pace_s_per_km
from coach.db import repositories
from coach.db.tables import ActivityRow, LapRow

DEFAULT_WEEK_COUNT = 12  # /api/weeks without dates: about 3 months


class ActivityNotFoundError(LookupError):
    """An activity id that is not in the database."""

    def __init__(self, activity_id: int) -> None:
        super().__init__(f"Unknown activity id: {activity_id}")
        self.activity_id = activity_id


def list_activity_cards(
    session: Session,
    date_from: date,
    date_to: date,
    labels: Collection[str] = (),
    unlabelled: bool = False,
) -> list[ActivityCard]:
    """Cards of the runs whose local date is in [date_from, date_to], newest first.

    Label filter (F10), "or" logic: runs with at least one of `labels`, or without any
    label if `unlabelled`. Neither: every run.
    """
    rows = repositories.list_activities_between(
        session, date_from, date_to, labels=labels, unlabelled=unlabelled
    )
    return [_to_card(row) for row in rows]


def get_activity_detail(session: Session, activity_id: int) -> ActivityDetail | None:
    """One run with its laps, or None if the id is unknown."""
    row = repositories.get_activity(session, activity_id)
    if row is None:
        return None
    # Same offset for every lap: a run never changes timezone in V1.
    utc_offset = row.start_time_local - row.start_time_utc.replace(tzinfo=None)
    # Running totals: row.laps is ordered by lap_index (relationship order_by).
    laps = []
    start_distance_m = 0.0
    start_duration_s = 0.0
    for lap in row.laps:
        laps.append(_to_lap_summary(lap, utc_offset, start_distance_m, start_duration_s))
        start_distance_m += lap.distance_m
        start_duration_s += lap.timer_time_s
    label_rows = repositories.labels_by_activity(session, [row.id]).get(row.id, [])
    return ActivityDetail(
        card=_to_card(row), laps=laps, labels=[label.code for label in label_rows]
    )


def get_activity_neighbour(
    session: Session, activity_id: int, direction: NeighbourDirection
) -> ActivityNeighbour | None:
    """The run just before (previous: older) or after (next: newer) a run, among every run
    in the database, by start time; None at either end.

    Raises ActivityNotFoundError if the id is unknown: None already means "no neighbour".
    """
    row = repositories.get_activity(session, activity_id)
    if row is None:
        raise ActivityNotFoundError(activity_id)
    neighbour_id = repositories.neighbour_activity_id(
        session, row.start_time_utc, row.id, older=direction is NeighbourDirection.PREVIOUS
    )
    return None if neighbour_id is None else ActivityNeighbour(id=neighbour_id)


def default_week_period(today: date) -> tuple[date, date]:
    """The last DEFAULT_WEEK_COUNT weeks, current week included: (Monday, today)."""
    return _monday(today) - timedelta(weeks=DEFAULT_WEEK_COUNT - 1), today


def list_week_summaries(
    session: Session,
    date_from: date,
    date_to: date,
    today: date,
    labels: Collection[str] = (),
    unlabelled: bool = False,
) -> WeekList:
    """Every ISO week touched by [date_from, date_to], whole weeks, newest first, no gap.

    `today` is a parameter (not `date.today()`) so the current week can be tested.
    Label filter as in list_activity_cards: the totals only count the filtered runs.
    """
    first_monday = _monday(date_from)
    last_monday = _monday(date_to)
    rows = repositories.list_activities_between(
        session,
        first_monday,
        last_monday + timedelta(days=6),
        labels=labels,
        unlabelled=unlabelled,
    )
    # Group on the keys stored by `coach process`; rows come newest first, so each
    # week's list stays newest first.
    cards_by_week: dict[tuple[int, int], list[ActivityCard]] = {}
    for row in rows:
        cards_by_week.setdefault((row.iso_year, row.iso_week), []).append(_to_card(row))

    weeks = []
    monday = last_monday
    while monday >= first_monday:
        iso_year, iso_week, _weekday = monday.isocalendar()
        cards = cards_by_week.get((iso_year, iso_week), [])  # no run: empty week, totals at 0
        weeks.append(_week_summary(monday, cards, today))
        monday -= timedelta(weeks=1)
    return WeekList(weeks=weeks)


def _week_summary(monday: date, cards: list[ActivityCard], today: date) -> WeekSummary:
    iso_year, iso_week, _weekday = monday.isocalendar()
    sunday = monday + timedelta(days=6)
    return WeekSummary(
        iso_year=iso_year,
        iso_week=iso_week,
        week_start=monday,
        distance_m=sum(card.distance_m for card in cards),
        duration_s=sum(card.duration_s for card in cards),
        run_count=len(cards),
        is_complete=sunday < today,
        activities=cards,
    )


def _monday(day: date) -> date:
    """Monday of the week of `day` (weekday(): Monday = 0 ... Sunday = 6)."""
    return day - timedelta(days=day.weekday())


def _to_card(row: ActivityRow) -> ActivityCard:
    return ActivityCard(
        id=row.id,
        name=row.name or None,  # "" in the Garmin JSON: no name either
        start_time_local=row.start_time_local,
        distance_m=row.distance_m,
        duration_s=row.timer_time_s,
        avg_pace_s_per_km=pace_s_per_km(row.distance_m, row.timer_time_s),
        avg_hr=row.avg_hr,
    )


def _to_lap_summary(
    lap: LapRow, utc_offset: timedelta, start_distance_m: float, start_duration_s: float
) -> LapSummary:
    return LapSummary(
        index=lap.lap_index,
        start_time_local=_to_local(lap.start_time_utc, utc_offset),
        end_time_local=_to_local(lap.end_time_utc, utc_offset),
        distance_m=lap.distance_m,
        duration_s=lap.timer_time_s,
        avg_pace_s_per_km=pace_s_per_km(lap.distance_m, lap.timer_time_s),
        avg_hr=lap.avg_hr,
        max_hr=lap.max_hr,
        trigger=lap.trigger,
        start_distance_m=start_distance_m,
        end_distance_m=start_distance_m + lap.distance_m,
        start_duration_s=start_duration_s,
        end_duration_s=start_duration_s + lap.timer_time_s,
    )


def _to_local(instant_utc: datetime, utc_offset: timedelta) -> datetime:
    """Aware UTC instant -> naive local wall-clock time."""
    return instant_utc.replace(tzinfo=None) + utc_offset
