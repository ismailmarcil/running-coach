"""Activity card and per-lap detail (F4): database rows -> read models.

Shared by the API and, later, the coach. The caller provides the Session.
"""

from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from coach.analytics.models import ActivityCard, ActivityDetail, LapSummary
from coach.db import repositories
from coach.db.tables import ActivityRow, LapRow


def list_activity_cards(session: Session, date_from: date, date_to: date) -> list[ActivityCard]:
    """Cards of the runs whose local date is in [date_from, date_to], newest first."""
    rows = repositories.list_activities_between(session, date_from, date_to)
    return [_to_card(row) for row in rows]


def get_activity_detail(session: Session, activity_id: int) -> ActivityDetail | None:
    """One run with its laps, or None if the id is unknown."""
    row = repositories.get_activity(session, activity_id)
    if row is None:
        return None
    # Same offset for every lap: a run never changes timezone in V1.
    utc_offset = row.start_time_local - row.start_time_utc.replace(tzinfo=None)
    laps = [_to_lap_summary(lap, utc_offset) for lap in row.laps]
    return ActivityDetail(card=_to_card(row), laps=laps)


def _title(name: str | None, local_date: date) -> str:
    """Garmin Connect name, else a default built from the local date."""
    return name or f"Course du {local_date:%d/%m/%Y}"


def _pace(duration_s: float, distance_m: float) -> float | None:
    """Average pace in s/km, None when there is no distance (avoids a division by 0)."""
    if distance_m <= 0:
        return None
    return duration_s / distance_m * 1000


def _to_card(row: ActivityRow) -> ActivityCard:
    return ActivityCard(
        id=row.id,
        title=_title(row.name, row.local_date),
        start_time_local=row.start_time_local,
        distance_m=row.distance_m,
        duration_s=row.timer_time_s,
        avg_pace_s_per_km=_pace(row.timer_time_s, row.distance_m),
        avg_hr=row.avg_hr,
    )


def _to_lap_summary(lap: LapRow, utc_offset: timedelta) -> LapSummary:
    return LapSummary(
        index=lap.lap_index,
        start_time_local=_to_local(lap.start_time_utc, utc_offset),
        end_time_local=_to_local(lap.end_time_utc, utc_offset),
        distance_m=lap.distance_m,
        duration_s=lap.timer_time_s,
        avg_pace_s_per_km=_pace(lap.timer_time_s, lap.distance_m),
        avg_hr=lap.avg_hr,
        max_hr=lap.max_hr,
        trigger=lap.trigger,
    )


def _to_local(instant_utc: datetime, utc_offset: timedelta) -> datetime:
    """Aware UTC instant -> naive local wall-clock time."""
    return instant_utc.replace(tzinfo=None) + utc_offset
