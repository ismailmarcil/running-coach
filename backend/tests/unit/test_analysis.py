"""Unit tests for the EF service (F9, analytics/analysis.py): database -> ef-1 -> read models.

Hand-built runs in an in-memory database: flat laps of 10 min at 6:00 /km, so each EF is
easy to check by hand (EF = speed in m/min / HR). The rules of ef-1 themselves are tested
in test_ef.py; here, what matters is what the service reads, chooses and returns.
"""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.analytics import profile
from coach.analytics.analysis import get_activity_analysis, get_ef_series
from coach.analytics.ef import DecouplingVerdict, Flag, Reason, Reliability
from coach.analytics.labels import set_activity_labels
from coach.analytics.models import ActivityAnalysis, EfSeries
from coach.analytics.parameters import DEFAULT_PARAMETERS
from coach.db.engine import make_engine, upgrade_schema
from coach.db.tables import ActivityRow, LapRow

PARAMS = DEFAULT_PARAMETERS
EASY = 1000 / 360  # 6:00 /km, in m/s
LAP_S = 10 * 60
LOCAL_OFFSET = timedelta(hours=1)
WATCH_HR_MAX = 200  # aerobic ceiling: 160 bpm
FROM = date(2026, 10, 1)
TO = date(2026, 10, 31)


@pytest.fixture
def engine() -> Engine:
    engine = make_engine(Path(":memory:"))
    upgrade_schema(engine)  # built by the migrations: the label catalogue (F10) is there
    return engine


def ef_at(hr: int) -> float:
    """Expected EF of a run at 6:00 /km: metres per minute / beats per minute."""
    return EASY * 60 / hr


def add_run(
    engine: Engine,
    day: date,
    hr: int = 145,
    lap_count: int = 4,
    watch_hr_max: int | None = WATCH_HR_MAX,
) -> int:
    """One flat run at 7:00 UTC (8:00 local), laps of 10 min at 6:00 /km. Returns its id."""
    start = datetime(day.year, day.month, day.day, 7, 0, tzinfo=UTC)
    laps = [
        LapRow(
            lap_index=index,
            start_time_utc=start + (index - 1) * timedelta(seconds=LAP_S),
            end_time_utc=start + index * timedelta(seconds=LAP_S),
            distance_m=EASY * LAP_S,
            timer_time_s=LAP_S,
            elapsed_time_s=LAP_S,
            avg_speed_mps=EASY,
            avg_hr=hr,
            max_hr=hr + 5,
            trigger="time",
            ascent_m=0.0,  # known and flat: no grade flag
            descent_m=0.0,
        )
        for index in range(1, lap_count + 1)
    ]
    run = ActivityRow(
        source="garmin",
        external_id=day.isoformat(),
        sha256=day.isoformat(),
        device_serial=None,
        time_created=start,
        sport="running",
        sub_sport=None,
        name=None,
        start_time_utc=start,
        start_time_local=start.replace(tzinfo=None) + LOCAL_OFFSET,
        local_date=day,
        iso_year=day.isocalendar().year,
        iso_week=day.isocalendar().week,
        year=day.year,
        month=day.month,
        distance_m=EASY * LAP_S * lap_count,
        timer_time_s=LAP_S * lap_count,
        elapsed_time_s=LAP_S * lap_count,
        avg_speed_mps=EASY,
        avg_hr=hr,
        max_hr=hr + 5,
        watch_hr_max=watch_hr_max,
        laps=laps,
    )
    with Session(engine) as session, session.begin():
        session.add(run)
        session.flush()  # assigns the id
        return run.id


def analysis_of(engine: Engine, activity_id: int) -> ActivityAnalysis | None:
    with Session(engine) as session:
        return get_activity_analysis(session, activity_id, PARAMS)


def series(engine: Engine) -> EfSeries:
    with Session(engine) as session:
        return get_ef_series(session, FROM, TO, PARAMS)


# --- One run --------------------------------------------------------------------------------


def test_an_unknown_id_gives_none(engine: Engine) -> None:
    assert analysis_of(engine, 999) is None


def test_a_steady_run_gives_its_ef_and_its_portion_in_local_time(engine: Engine) -> None:
    run_id = add_run(engine, FROM)

    result = analysis_of(engine, run_id)

    assert result is not None
    assert result.activity_id == run_id
    assert result.algorithm_version == "ef-1"
    assert result.analysable
    assert result.ef == pytest.approx(1.15, abs=0.005)  # spec: 6:00 /km at 145 bpm -> 1.15
    assert result.decoupling_pct == pytest.approx(0.0)
    assert result.decoupling_verdict == DecouplingVerdict.STABLE
    assert result.flags == []
    assert result.reliability == Reliability.HIGH
    assert result.portion is not None
    assert (result.portion.first_lap, result.portion.last_lap) == (1, 4)
    assert result.portion.start_time_local == datetime(2026, 10, 1, 8, 0)
    assert result.portion.end_time_local == datetime(2026, 10, 1, 8, 40)
    assert result.portion.duration_s == 4 * LAP_S


def test_the_entered_hr_max_wins_over_the_watch(engine: Engine) -> None:
    """145 bpm: aerobic with the watch HR max (ceiling 160), not with 170 entered (136)."""
    run_id = add_run(engine, FROM, hr=145, watch_hr_max=WATCH_HR_MAX)
    with Session(engine) as session, session.begin():
        profile.set_hr_max(session, 170)

    result = analysis_of(engine, run_id)

    assert result is not None
    assert not result.analysable
    assert result.reasons == [Reason.NO_STEADY_PORTION]
    assert result.decoupling_verdict is None


def test_without_any_hr_max_the_run_is_flagged(engine: Engine) -> None:
    run_id = add_run(engine, FROM, watch_hr_max=None)

    result = analysis_of(engine, run_id)

    assert result is not None
    assert result.flags == [Flag.HR_MAX_UNKNOWN]


# --- Series over a period -------------------------------------------------------------------


def test_the_series_keeps_eligible_runs_of_the_period_oldest_first(engine: Engine) -> None:
    add_run(engine, FROM - timedelta(days=1))  # before the period
    first = add_run(engine, FROM)
    add_run(engine, FROM + timedelta(days=2), lap_count=1)  # 10 min: too short, not eligible
    second = add_run(engine, TO)
    add_run(engine, TO + timedelta(days=1))  # after the period

    result = series(engine)

    assert [point.activity_id for point in result.points] == [first, second]
    assert result.points[0].local_date == FROM
    assert result.points[0].reliability == Reliability.HIGH
    assert result.eligible_count == 2


def test_fewer_than_5_eligible_runs_give_no_trend(engine: Engine) -> None:
    for day in range(4):
        add_run(engine, FROM + timedelta(days=day))

    result = series(engine)

    assert not result.has_trend
    assert result.min_runs_for_trend == 5
    assert all(point.trend_ef is None for point in result.points)


def test_the_trend_uses_the_runs_just_before_the_period_without_counting_them(
    engine: Engine,
) -> None:
    add_run(engine, FROM - timedelta(days=27), hr=125)  # still in the window of FROM
    add_run(engine, FROM - timedelta(days=28), hr=120)  # out of the window of FROM
    for day in range(5):
        add_run(engine, FROM + timedelta(days=day), hr=150)

    result = series(engine)

    assert result.has_trend
    assert result.eligible_count == 5
    assert result.points[0].ef == pytest.approx(ef_at(150))
    assert result.points[0].trend_ef == pytest.approx((ef_at(125) + ef_at(150)) / 2)


# --- Labels (F10) ---------------------------------------------------------------------------


def label(engine: Engine, run_id: int, codes: list[str]) -> None:
    with Session(engine) as session, session.begin():
        set_activity_labels(session, run_id, codes)


def test_an_intervals_run_is_excluded_by_its_label(engine: Engine) -> None:
    run_id = add_run(engine, FROM)  # steady and aerobic: analysable without its label
    label(engine, run_id, ["intervals"])

    result = analysis_of(engine, run_id)

    assert result is not None
    assert not result.analysable
    assert result.reasons == [Reason.EXCLUDED_BY_LABEL]
    assert result.ef is None


def test_an_easy_run_above_the_ceiling_is_analysed(engine: Engine) -> None:
    unlabelled = add_run(engine, FROM, hr=170)  # ceiling 160: no usable lap
    easy = add_run(engine, FROM + timedelta(days=1), hr=170)
    label(engine, easy, ["easy"])

    without_label = analysis_of(engine, unlabelled)
    with_label = analysis_of(engine, easy)

    assert without_label is not None and not without_label.analysable
    assert with_label is not None
    assert with_label.analysable
    assert with_label.ef == pytest.approx(ef_at(170))


def test_the_series_leaves_out_a_run_excluded_by_its_label(engine: Engine) -> None:
    kept = add_run(engine, FROM)
    excluded = add_run(engine, FROM + timedelta(days=1))
    label(engine, excluded, ["race"])

    result = series(engine)

    assert [point.activity_id for point in result.points] == [kept]
