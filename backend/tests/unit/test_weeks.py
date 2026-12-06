"""Unit tests for the weekly summary (F5, analytics/services/activities.py).

Runs are inserted with chosen local and UTC times (no FIT needed), so each spec
criterion gets exactly the case it describes. `today` is fixed: no dependency on the
real date.
"""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.analytics.models import WeekSummary
from coach.analytics.services.activities import (
    DEFAULT_WEEK_COUNT,
    default_week_period,
    list_week_summaries,
)
from coach.db import repositories
from coach.db.engine import make_engine, upgrade_schema
from coach.domain.models import ParsedActivity

TODAY = date(2026, 10, 28)  # Wednesday of ISO week 44 (Monday 26/10)


@pytest.fixture
def engine() -> Engine:
    engine = make_engine(Path(":memory:"))
    upgrade_schema(engine)  # built by the migrations: the label catalogue (F10) is there
    return engine


def add_run(
    engine: Engine,
    external_id: str,
    local: datetime,
    utc_offset_h: int = 2,
    distance_m: float = 10000.0,
    timer_time_s: float = 3000.0,
) -> None:
    """Store a run starting at `local` (wall-clock time), `utc_offset_h` hours ahead of UTC."""
    start_utc = (local - timedelta(hours=utc_offset_h)).replace(tzinfo=UTC)
    activity = ParsedActivity(
        device_serial=None,
        time_created=start_utc,
        sport="running",
        sub_sport="generic",
        start_time_utc=start_utc,
        start_time_local=local,
        distance_m=distance_m,
        timer_time_s=timer_time_s,
        elapsed_time_s=timer_time_s,
        avg_speed_mps=distance_m / timer_time_s,
        avg_hr=150,
        max_hr=170,
        watch_hr_max=None,
        laps=(),
        records=(),
        skipped_records=0,
    )
    with Session(engine) as session, session.begin():
        repositories.insert_activity(session, "garmin", external_id, external_id, None, activity)


def weeks_between(
    engine: Engine,
    date_from: date,
    date_to: date,
    labels: list[str] | None = None,
    unlabelled: bool = False,
) -> list[WeekSummary]:
    with Session(engine) as session:
        return list_week_summaries(
            session, date_from, date_to, TODAY, labels=labels or [], unlabelled=unlabelled
        ).weeks


def week_starting(weeks: list[WeekSummary], monday: date) -> WeekSummary:
    (week,) = [week for week in weeks if week.week_start == monday]
    return week


# ---- spec acceptance criteria ----


def test_run_on_monday_0030_local_counts_in_the_week_of_that_monday(engine: Engine) -> None:
    """Monday 19/10 00:30 in Paris = Sunday 18/10 22:30 UTC: week of Monday 19/10."""
    add_run(engine, "1", datetime(2026, 10, 19, 0, 30), utc_offset_h=2)

    weeks = weeks_between(engine, date(2026, 10, 12), date(2026, 10, 25))

    assert week_starting(weeks, date(2026, 10, 19)).run_count == 1
    assert week_starting(weeks, date(2026, 10, 12)).run_count == 0


def test_week_without_run_is_present_with_zeros(engine: Engine) -> None:
    add_run(engine, "1", datetime(2026, 10, 7, 18, 0))
    add_run(engine, "2", datetime(2026, 10, 21, 18, 0))

    weeks = weeks_between(engine, date(2026, 10, 5), date(2026, 10, 25))

    empty = week_starting(weeks, date(2026, 10, 12))
    assert (empty.run_count, empty.distance_m, empty.duration_s) == (0, 0.0, 0.0)
    assert empty.activities == []
    assert len(weeks) == 3  # no gap


def test_current_week_is_incomplete_and_past_weeks_are_complete(engine: Engine) -> None:
    weeks = weeks_between(engine, date(2026, 10, 19), date(2026, 11, 2))

    assert [(week.week_start, week.is_complete) for week in weeks] == [
        (date(2026, 11, 2), False),  # future week: not over either
        (date(2026, 10, 26), False),  # current week (TODAY is Wednesday 28/10)
        (date(2026, 10, 19), True),
    ]


def test_week_over_two_months_adds_up_runs_of_both_months(engine: Engine) -> None:
    """Week of Monday 28/09 to Sunday 04/10."""
    add_run(engine, "1", datetime(2026, 9, 30, 18, 0), distance_m=8000.0, timer_time_s=2400.0)
    add_run(engine, "2", datetime(2026, 10, 3, 9, 0), distance_m=12000.0, timer_time_s=3900.0)

    (week,) = weeks_between(engine, date(2026, 9, 28), date(2026, 10, 4))

    assert (week.iso_year, week.iso_week, week.week_start) == (2026, 40, date(2026, 9, 28))
    assert week.run_count == 2
    assert week.distance_m == 20000.0
    assert week.duration_s == 6300.0


def test_week_with_a_clock_change_is_correct(engine: Engine) -> None:
    """Paris goes from UTC+2 to UTC+1 on Sunday 25/10/2026: both runs are in week 43,
    and durations (timer time) are not affected by the clock change."""
    add_run(engine, "1", datetime(2026, 10, 24, 18, 0), utc_offset_h=2, timer_time_s=3000.0)
    add_run(engine, "2", datetime(2026, 10, 25, 18, 0), utc_offset_h=1, timer_time_s=3600.0)

    weeks = weeks_between(engine, date(2026, 10, 19), date(2026, 10, 26))

    week_43 = week_starting(weeks, date(2026, 10, 19))
    assert (week_43.iso_week, week_43.run_count, week_43.duration_s) == (43, 2, 6600.0)
    assert week_starting(weeks, date(2026, 10, 26)).run_count == 0


# ---- other behaviours ----


def test_period_is_extended_to_whole_weeks(engine: Engine) -> None:
    """from = Wednesday, to = Wednesday: runs on Monday and Sunday of those weeks count."""
    add_run(engine, "monday", datetime(2026, 10, 5, 18, 0))
    add_run(engine, "sunday", datetime(2026, 10, 18, 10, 0))

    weeks = weeks_between(engine, date(2026, 10, 7), date(2026, 10, 14))

    assert [week.run_count for week in weeks] == [1, 1]


def test_weeks_and_their_runs_are_newest_first(engine: Engine) -> None:
    add_run(engine, "tuesday", datetime(2026, 10, 13, 18, 0))
    add_run(engine, "saturday", datetime(2026, 10, 17, 9, 0))

    weeks = weeks_between(engine, date(2026, 10, 5), date(2026, 10, 18))

    assert [week.week_start for week in weeks] == [date(2026, 10, 12), date(2026, 10, 5)]
    starts = [card.start_time_local.date() for card in weeks[0].activities]
    assert starts == [date(2026, 10, 17), date(2026, 10, 13)]


def test_december_31_is_in_week_1_of_the_next_iso_year(engine: Engine) -> None:
    add_run(engine, "1", datetime(2025, 12, 31, 18, 59), utc_offset_h=1)

    (week,) = weeks_between(engine, date(2025, 12, 31), date(2025, 12, 31))

    assert (week.iso_year, week.iso_week, week.week_start) == (2026, 1, date(2025, 12, 29))
    assert week.run_count == 1


def test_default_period_covers_12_weeks_with_the_current_one(engine: Engine) -> None:
    date_from, date_to = default_week_period(TODAY)

    weeks = weeks_between(engine, date_from, date_to)

    assert (date_from, date_to) == (date(2026, 8, 10), TODAY)  # a Monday, 11 weeks back
    assert len(weeks) == DEFAULT_WEEK_COUNT == 12
    assert weeks[0].week_start == date(2026, 10, 26)


# ---- label filter (F10) ----


def set_labels(engine: Engine, external_id: str, codes: list[str]) -> None:
    with Session(engine) as session, session.begin():
        repositories.replace_activity_labels(session, "garmin", external_id, codes)


def test_weekly_totals_only_count_the_filtered_runs(engine: Engine) -> None:
    add_run(engine, "long", datetime(2026, 10, 13, 18, 0), distance_m=20000.0, timer_time_s=7200)
    add_run(engine, "plain", datetime(2026, 10, 15, 18, 0), distance_m=5000.0, timer_time_s=1800)
    set_labels(engine, "long", ["long"])

    (labelled,) = weeks_between(engine, date(2026, 10, 12), date(2026, 10, 18), labels=["long"])
    (unlabelled,) = weeks_between(engine, date(2026, 10, 12), date(2026, 10, 18), unlabelled=True)

    assert (labelled.run_count, labelled.distance_m, labelled.duration_s) == (1, 20000.0, 7200)
    assert [card.distance_m for card in labelled.activities] == [20000.0]
    assert (unlabelled.run_count, unlabelled.distance_m, unlabelled.duration_s) == (
        1,
        5000.0,
        1800,
    )


def test_a_week_without_any_filtered_run_is_present_with_zeros(engine: Engine) -> None:
    add_run(engine, "plain", datetime(2026, 10, 13, 18, 0))

    (week,) = weeks_between(engine, date(2026, 10, 12), date(2026, 10, 18), labels=["race"])

    assert (week.run_count, week.distance_m, week.duration_s) == (0, 0.0, 0.0)
    assert week.activities == []
