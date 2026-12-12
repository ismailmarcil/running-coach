"""Unit tests for the EF over a period (Progress page, science.md §9):
analytics/services/progress.py.

Hand-built runs in an in-memory database (stored_runs.py). The formulas (4-week average,
Theil-Sen, change in %) are tested in test_trends.py; here, what matters is which runs
the service reads and counts, and when it shows an average or a trend line. The
internal result (compute_ef_period) is tested at the end: what it adds for the coach.
"""

from collections.abc import Collection
from datetime import date, timedelta

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.analytics.models import EfSeries
from coach.analytics.science.common.hr_max import HrMaxSource
from coach.analytics.science.common.parameters import DEFAULT_PARAMETERS
from coach.analytics.science.common.trends import TrendVerdict
from coach.analytics.science.ef.ef import Flag, Reason
from coach.analytics.services.analysis import get_activity_analysis
from coach.analytics.services.profile import set_hr_max
from coach.analytics.services.progress import (
    EfPeriod,
    compute_ef_period,
    get_ef_series,
)
from stored_runs import EASY, FROM, LAP_S, TO, add_run, ef_at, label, new_engine

PARAMS = DEFAULT_PARAMETERS


@pytest.fixture
def engine() -> Engine:
    return new_engine()


def series(engine: Engine, labels: Collection[str] = (), unlabelled: bool = False) -> EfSeries:
    with Session(engine) as session:
        return get_ef_series(session, FROM, TO, PARAMS, labels, unlabelled)


def day(offset: int) -> date:
    return FROM + timedelta(days=offset)


# --- Runs of the period -------------------------------------------------------------------


def test_the_series_keeps_eligible_runs_of_the_period_oldest_first(engine: Engine) -> None:
    add_run(engine, day(-1))  # before the period
    first = add_run(engine, FROM)
    add_run(engine, day(2), lap_count=1)  # 10 min: only the warm-up, not eligible
    second = add_run(engine, TO)
    add_run(engine, TO + timedelta(days=1))  # after the period

    result = series(engine)

    assert [point.activity_id for point in result.points] == [first, second]
    assert result.points[0].local_date == FROM
    assert result.eligible_count == 2
    assert result.run_count == 3  # the too short run counts, the runs outside do not


def test_a_point_carries_the_analysis_of_its_run(engine: Engine) -> None:
    # A warm-up lap before 4 laps at 6:00 /km and 145 bpm: the run totals (6:36 /km on
    # average, 140 bpm) differ from the portion's, which the point must give.
    run_id = add_run(engine, FROM, hr=145, lap_count=4, warm_up=True, name="Sortie facile")
    add_run(engine, day(1))  # no name: None, the front shows a default

    with Session(engine) as session:
        analysis = get_activity_analysis(session, run_id, PARAMS)
    point, unnamed = series(engine).points

    assert analysis is not None
    assert analysis.portion is not None and analysis.portion.first_lap == 2
    assert point.name == "Sortie facile"
    assert unnamed.name is None
    assert point.ef == analysis.ef
    assert point.decoupling_pct == analysis.decoupling_pct
    assert point.reliability == analysis.reliability
    assert point.avg_pace_s_per_km == pytest.approx(1000 / EASY)
    assert point.avg_hr == pytest.approx(145)
    assert point.ef == pytest.approx(1000 / point.avg_pace_s_per_km * 60 / point.avg_hr)
    assert point.portion_distance_m == analysis.portion.distance_m
    assert point.portion_distance_m == pytest.approx(EASY * 4 * LAP_S)
    assert point.portion_duration_s == analysis.portion.duration_s == 4 * LAP_S


# --- 4-week average (science.md §9) --------------------------------------------------------


def test_the_average_needs_3_runs_in_the_window(engine: Engine) -> None:
    for offset, hr in [(0, 140), (1, 145), (2, 150)]:
        add_run(engine, day(offset), hr=hr)

    result = series(engine)

    assert [point.trend_ef for point in result.points] == [
        None,
        None,
        pytest.approx((ef_at(140) + ef_at(145) + ef_at(150)) / 3),
    ]


def test_the_average_uses_the_runs_just_before_the_period_without_counting_them(
    engine: Engine,
) -> None:
    add_run(engine, day(-28), hr=120)  # out of the window of FROM
    add_run(engine, day(-27), hr=125)  # still in the window of FROM
    add_run(engine, day(-20), hr=130)
    add_run(engine, FROM, hr=150)

    result = series(engine)

    assert result.run_count == result.eligible_count == 1
    assert result.points[0].trend_ef == pytest.approx((ef_at(125) + ef_at(130) + ef_at(150)) / 3)


# --- Label filter (F10) --------------------------------------------------------------------


def test_the_filter_also_applies_to_the_runs_before_the_period(engine: Engine) -> None:
    for offset, hr, labels in [
        (-10, 120, ["long"]),
        (-5, 125, []),  # unlabelled: left out of the average of a "long" filter
        (-3, 130, ["long"]),
        (0, 150, ["long"]),
        (1, 145, []),
    ]:
        run_id = add_run(engine, day(offset), hr=hr)
        label(engine, run_id, labels)

    long_runs = series(engine, labels=["long"])
    unfiltered = series(engine)

    assert long_runs.run_count == 1
    assert long_runs.points[0].trend_ef == pytest.approx((ef_at(120) + ef_at(130) + ef_at(150)) / 3)
    assert unfiltered.run_count == 2
    assert unfiltered.points[0].trend_ef == pytest.approx(
        (ef_at(120) + ef_at(125) + ef_at(130) + ef_at(150)) / 4
    )
    assert series(engine, labels=["long"], unlabelled=True).run_count == 2  # "or" logic


def test_run_count_includes_runs_excluded_by_their_label(engine: Engine) -> None:
    kept = add_run(engine, FROM)
    excluded = add_run(engine, day(1))
    label(engine, excluded, ["race"])

    result = series(engine)

    assert [point.activity_id for point in result.points] == [kept]
    assert (result.run_count, result.eligible_count) == (2, 1)


# --- Overall trend (science.md §9) ---------------------------------------------------------


@pytest.mark.parametrize(
    ("offsets", "has_trend"),
    [
        ([0, 4, 8, 12, 14], True),  # 5 runs over 14 days: the minimum
        ([0, 3, 6, 9, 13], False),  # 5 runs over 13 days
        ([0, 7, 14, 21], False),  # 21 days but 4 runs
    ],
    ids=["5 runs over 14 days", "13 days", "4 runs"],
)
def test_the_trend_needs_5_runs_over_14_days(
    engine: Engine, offsets: list[int], has_trend: bool
) -> None:
    for offset in offsets:
        add_run(engine, day(offset))

    result = series(engine)

    assert result.has_trend is has_trend
    assert (result.trend_line is not None) is has_trend
    assert (result.change_pct is not None) is has_trend
    assert (result.min_runs_for_trend, result.min_trend_span_days) == (5, 14)


def test_a_bad_last_run_does_not_tilt_the_trend(engine: Engine) -> None:
    # 4 runs at 145 bpm, then a last one at 150 (the aerobic ceiling): 4 pairwise slopes
    # out of 10 are negative, the 6 others are 0, so the median slope is 0 and the line
    # stays at ef_at(145). Least squares would give a falling line.
    for offset in [0, 4, 8, 12]:
        add_run(engine, day(offset), hr=145)
    add_run(engine, day(16), hr=150)

    result = series(engine)

    assert result.trend_line is not None
    assert (result.trend_line.start_date, result.trend_line.end_date) == (FROM, day(16))
    assert result.trend_line.start_ef == pytest.approx(ef_at(145))
    assert result.trend_line.end_ef == pytest.approx(ef_at(145))
    assert result.change_pct == pytest.approx(0.0)


def test_the_change_follows_the_line_from_the_first_to_the_last_run(engine: Engine) -> None:
    # HR falls by 1 bpm every 4 days: the EF rises. Not exactly a line (EF = k / HR), so
    # the expected value is the change along the line, whatever its exact slope.
    for index, offset in enumerate([0, 4, 8, 12, 16]):
        add_run(engine, day(offset), hr=150 - index)

    result = series(engine)

    assert result.trend_line is not None
    line = result.trend_line
    assert line.start_ef == pytest.approx(ef_at(150), rel=1e-3)
    assert line.end_ef == pytest.approx(ef_at(146), rel=1e-3)
    assert result.change_pct == pytest.approx((line.end_ef - line.start_ef) / line.start_ef * 100)
    assert result.change_pct > 0


# --- Internal result: what the coach reads (compute_ef_period) ----------------------------


def period(engine: Engine, labels: Collection[str] = ()) -> EfPeriod:
    with Session(engine) as session:
        return compute_ef_period(session, FROM, TO, PARAMS, labels)


def enter_hr_max(engine: Engine, bpm: int) -> None:
    with Session(engine) as session, session.begin():
        set_hr_max(session, bpm)


def test_a_run_carries_its_labels_flags_and_gap_to_the_ceiling(engine: Engine) -> None:
    # Watch HR max 200: ceiling 150, a run at 145 bpm is 5 bpm below it. No corrected
    # elevation: grade_unknown.
    run_id = add_run(engine, FROM, hr=145, elevation_gain_m=None, elevation_loss_m=None)
    label(engine, run_id, ["easy", "trail"])

    (run,) = period(engine).runs

    assert run.activity_id == run_id
    assert run.labels == ("easy", "trail")
    assert run.flags == (Flag.GRADE_UNKNOWN,)
    assert run.hr_above_ceiling_bpm == pytest.approx(-5)


def test_the_gap_uses_the_entered_hr_max_like_the_analysis(engine: Engine) -> None:
    # Entered 180: ceiling 135, so 145 bpm is 10 above it. The run stays eligible only
    # through its aerobic label, with the flag above_aerobic_ceiling.
    run_id = add_run(engine, FROM, hr=145)
    label(engine, run_id, ["easy"])
    enter_hr_max(engine, 180)

    result = period(engine)

    (run,) = result.runs
    assert run.hr_above_ceiling_bpm == pytest.approx(10)
    assert Flag.ABOVE_AEROBIC_CEILING in run.flags
    assert (result.hr_max_bpm, result.hr_max_source) == (180, HrMaxSource.ENTERED)
    assert result.aerobic_ceiling_bpm == pytest.approx(135)


def test_without_entered_hr_max_the_profile_shows_the_latest_watch_value(engine: Engine) -> None:
    # Watch 196: ceiling 147, a run at 145 bpm is 2 below it; watch 200: 5 below.
    add_run(engine, FROM, watch_hr_max=196)
    add_run(engine, day(1), watch_hr_max=200)
    add_run(engine, day(2), watch_hr_max=None)  # no value: the one before is the latest

    result = period(engine)

    assert (result.hr_max_bpm, result.hr_max_source) == (200, HrMaxSource.WATCH)
    assert result.aerobic_ceiling_bpm == pytest.approx(150)
    # Each run: the ceiling of its own watch value; none without one.
    assert [run.hr_above_ceiling_bpm for run in result.runs] == [
        pytest.approx(-2),
        pytest.approx(-5),
        None,
    ]


def test_without_any_hr_max_there_is_no_ceiling_and_no_gap(engine: Engine) -> None:
    add_run(engine, FROM, watch_hr_max=None)

    result = period(engine)

    assert (result.hr_max_bpm, result.hr_max_source, result.aerobic_ceiling_bpm) == (
        None,
        None,
        None,
    )
    assert result.runs[0].hr_above_ceiling_bpm is None


def test_the_gap_to_the_4_week_average_is_in_percent_of_the_average(engine: Engine) -> None:
    for offset, hr in [(0, 145), (1, 145), (2, 150)]:
        add_run(engine, day(offset), hr=hr)

    runs = period(engine).runs

    mean = (2 * ef_at(145) + ef_at(150)) / 3
    assert [run.avg_4w for run in runs] == [None, None, pytest.approx(mean)]
    assert [run.ef_vs_avg_4w_pct for run in runs] == [
        None,
        None,
        pytest.approx((ef_at(150) - mean) / mean * 100),
    ]
    assert runs[2].ef_vs_avg_4w_pct < 0  # higher HR, same pace: below the average


def test_runs_without_ef_of_the_period_are_listed_with_their_first_reason(
    engine: Engine,
) -> None:
    before = add_run(engine, day(-3))  # before the period: neither listed nor counted
    label(engine, before, ["race"])
    add_run(engine, FROM)
    race = add_run(engine, day(1), name="10K")
    label(engine, race, ["race"])

    result = period(engine)

    (excluded,) = result.excluded
    assert excluded.activity_id == race
    assert (excluded.local_date, excluded.name, excluded.labels) == (day(1), "10K", ("race",))
    assert excluded.distance_m == pytest.approx(EASY * 5 * LAP_S)
    assert excluded.reason == Reason.EXCLUDED_BY_LABEL
    assert result.run_count == 2


def test_runs_always_more_efficient_give_an_improving_trend(engine: Engine) -> None:
    # HR falls by 1 bpm every 4 days at the same pace: every pairwise slope is positive,
    # and with 5 runs the interval goes from the smallest to the largest (test_trends.py).
    for index, offset in enumerate([0, 4, 8, 12, 16]):
        add_run(engine, day(offset), hr=150 - index)

    trend = period(engine).trend

    assert trend is not None
    assert 0 < trend.change_ci_low_pct < trend.change_pct < trend.change_ci_high_pct
    assert trend.verdict == TrendVerdict.IMPROVING
    assert trend.change_pct == pytest.approx(series(engine).change_pct)  # same as the API


def test_a_dip_in_the_runs_gives_an_unclear_trend(engine: Engine) -> None:
    # The run of day 8 is worse than the one of day 4: one negative slope, 0 in the range.
    for offset, hr in [(0, 150), (4, 146), (8, 149), (12, 147), (16, 146)]:
        add_run(engine, day(offset), hr=hr)

    trend = period(engine).trend

    assert trend is not None
    assert trend.change_ci_low_pct < 0 < trend.change_ci_high_pct
    assert trend.verdict == TrendVerdict.UNCLEAR


def test_without_a_trend_line_there_is_no_interval_nor_verdict(engine: Engine) -> None:
    add_run(engine, FROM)

    assert period(engine).trend is None
