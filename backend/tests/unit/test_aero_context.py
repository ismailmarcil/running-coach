"""Unit tests for the contexts of Aero (aero/context.py): EF card and Activity page.

The values themselves are computed and tested in analytics (test_progress.py,
test_analysis.py): here, what matters is that the contexts copy them, with the rounding
and formats of the spec, give the same numbers as the pages, and, for the Activity page,
that the history is the right window, cut at the run.
"""

from datetime import timedelta

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.aero.context import (
    HISTORY_DAYS,
    build_activity_context,
    build_ef_context,
    format_duration,
    format_pace,
)
from coach.aero.models import ActivityCoachContext, EfCoachContext
from coach.analytics.science.common.hr_max import HrMaxSource
from coach.analytics.science.common.parameters import DEFAULT_PARAMETERS
from coach.analytics.science.common.trends import TrendVerdict
from coach.analytics.science.ef.ef import DecouplingVerdict, Reason, Reliability
from coach.analytics.services.analysis import get_activity_analysis
from coach.analytics.services.progress import get_ef_series
from stored_runs import EASY, FROM, LAP_S, TO, add_run, ef_at, label, new_engine

PARAMS = DEFAULT_PARAMETERS
DAY = TO  # the day of the Activity page's run


@pytest.fixture
def engine() -> Engine:
    return new_engine()


def context(
    engine: Engine, labels: list[str] | None = None, unlabelled: bool = False
) -> EfCoachContext:
    with Session(engine) as session:
        return build_ef_context(session, FROM, TO, PARAMS, labels or [], unlabelled)


def add_rising_runs(engine: Engine) -> list[int]:
    """5 runs over 16 days, HR falling by 1 bpm each time: a trend line, improving."""
    return [
        add_run(engine, FROM + timedelta(days=offset), hr=150 - index, name=f"Run {index}")
        for index, offset in enumerate([0, 4, 8, 12, 16])
    ]


@pytest.mark.parametrize(
    ("s_per_km", "text"),
    [(360, "6:00 /km"), (409.4, "6:49 /km"), (409.6, "6:50 /km"), (59.6, "1:00 /km")],
    ids=["whole minute", "rounded down", "rounded up", "never :60"],
)
def test_the_pace_is_written_in_minutes_and_seconds(s_per_km: float, text: str) -> None:
    assert format_pace(s_per_km) == text


def test_the_context_has_the_numbers_of_the_progress_page(engine: Engine) -> None:
    add_rising_runs(engine)

    result = context(engine)
    with Session(engine) as session:
        page = get_ef_series(session, FROM, TO, PARAMS)

    assert (result.run_count, result.eligible_count) == (page.run_count, page.eligible_count)
    assert [run.id for run in result.eligible_runs] == [p.activity_id for p in page.points]
    assert [run.ef for run in result.eligible_runs] == [round(p.ef, 2) for p in page.points]
    assert [run.avg_4w for run in result.eligible_runs] == [
        None if p.trend_ef is None else round(p.trend_ef, 2) for p in page.points
    ]
    assert result.trend is not None and page.change_pct is not None
    assert result.trend.change_pct == round(page.change_pct, 1)
    assert result.trend.verdict == TrendVerdict.IMPROVING


def test_a_run_is_rounded_and_formatted_as_the_spec_says(engine: Engine) -> None:
    # 5 laps of 10 min at 6:00 /km and 145 bpm, the first removed: a portion of 4 laps,
    # 40 min, 4 × 600 s × 2.778 m/s = 6667 m. Watch HR max 200: ceiling 150.
    run_id = add_run(engine, FROM, hr=145, name="Easy")
    label(engine, run_id, ["easy"])

    (run,) = context(engine).eligible_runs

    assert run.id == run_id
    assert (run.date, run.name, run.labels) == (FROM, "Easy", ["easy"])
    assert run.ef == round(EASY * 60 / 145, 2) == 1.15
    assert run.pace == "6:00 /km"
    assert run.avg_hr == 145
    assert run.portion_km == round(EASY * 4 * LAP_S / 1000, 1) == 6.7
    assert run.portion_min == 40
    assert run.hr_above_ceiling_bpm == -5
    assert run.decoupling_pct == 0.0
    assert (run.avg_4w, run.ef_vs_avg_4w) == (None, None)  # a single run in the window


def test_the_profile_and_the_excluded_runs_are_copied(engine: Engine) -> None:
    add_run(engine, FROM)
    race = add_run(engine, FROM + timedelta(days=1))
    label(engine, race, ["race"])

    result = context(engine)

    assert (result.profile.hr_max_bpm, result.profile.hr_max_source) == (
        200,
        HrMaxSource.WATCH,
    )
    assert result.profile.aerobic_ceiling_bpm == 150
    (excluded,) = result.excluded_runs
    assert (excluded.id, excluded.labels, excluded.reason) == (
        race,
        ["race"],
        Reason.EXCLUDED_BY_LABEL,
    )
    assert excluded.distance_km == round(EASY * 5 * LAP_S / 1000, 1) == 8.3


def test_the_filter_is_one_sorted_list_with_unlabelled(engine: Engine) -> None:
    assert context(engine).filter == []
    assert context(engine, ["long", "easy"], unlabelled=True).filter == [
        "easy",
        "long",
        "unlabelled",
    ]
    # The same filter in another order gives the same context (hence the same cache key).
    assert context(engine, ["long", "easy"]) == context(engine, ["easy", "long"])


def test_without_a_trend_line_the_trend_is_null(engine: Engine) -> None:
    add_run(engine, FROM)

    result = context(engine)

    assert result.trend is None
    assert (result.period.start, result.period.end) == (FROM, TO)


# --- Activity page ----------------------------------------------------------------------


def activity_context(engine: Engine, run_id: int) -> ActivityCoachContext:
    with Session(engine) as session:
        result = build_activity_context(session, run_id, PARAMS)
    assert result is not None
    return result


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(3130, "52:10"), (6125, "1:42:05"), (59.4, "0:59"), (3599.6, "1:00:00")],
    ids=["minutes", "hours", "rounded down", "never :60"],
)
def test_a_duration_is_written_in_minutes_or_hours(seconds: float, text: str) -> None:
    assert format_duration(seconds) == text


def test_an_unknown_run_has_no_context(engine: Engine) -> None:
    with Session(engine) as session:
        assert build_activity_context(session, 999, PARAMS) is None


def test_the_history_is_the_window_cut_at_the_run(engine: Engine) -> None:
    first_day = DAY - timedelta(days=HISTORY_DAYS - 1)
    add_run(engine, first_day - timedelta(days=1))  # one day too early
    oldest = add_run(engine, first_day)
    recent = add_run(engine, DAY - timedelta(days=10))
    earlier_same_day = add_run(engine, DAY, hour=5)
    run_id = add_run(engine, DAY, hour=7)
    add_run(engine, DAY, hour=9)  # the same day, after the run: its "future"

    history = activity_context(engine, run_id).history

    # Oldest first; neither the run itself nor what came after it.
    assert [run.id for run in history] == [oldest, recent, earlier_same_day]


def test_a_history_run_has_its_ef_or_its_reason(engine: Engine) -> None:
    easy = add_run(engine, DAY - timedelta(days=3))
    race = add_run(engine, DAY - timedelta(days=2))
    label(engine, race, ["race"])
    run_id = add_run(engine, DAY)

    analysed, excluded = activity_context(engine, run_id).history

    assert analysed.id == easy
    assert (analysed.ef, analysed.decoupling_pct) == (round(ef_at(145), 2), 0.0)
    assert analysed.decoupling_verdict == DecouplingVerdict.STABLE
    assert analysed.reason is None
    assert (analysed.distance_km, analysed.duration, analysed.pace) == (8.33, "50:00", "6:00 /km")
    assert excluded.id == race
    assert excluded.labels == ["race"]
    assert (excluded.ef, excluded.decoupling_pct, excluded.decoupling_verdict) == (
        None,
        None,
        None,
    )
    assert excluded.reason == Reason.EXCLUDED_BY_LABEL


def test_the_run_and_its_laps_are_formatted_as_the_spec_says(engine: Engine) -> None:
    # 5 laps of 10 min at 6:00 /km and 145 bpm: 5 × 600 s × 2.778 m/s = 8333 m, 50 min.
    run_id = add_run(engine, DAY, name="Easy")
    label(engine, run_id, ["easy"])

    result = activity_context(engine, run_id)

    run = result.run
    assert (run.id, run.date, run.name, run.labels) == (run_id, DAY, "Easy", ["easy"])
    assert run.distance_km == round(EASY * 5 * LAP_S / 1000, 2) == 8.33
    assert (run.duration, run.pace, run.avg_hr) == ("50:00", "6:00 /km", 145)
    assert [lap.index for lap in result.laps] == [1, 2, 3, 4, 5]
    lap = result.laps[0]
    assert (lap.distance_km, lap.duration, lap.pace) == (1.67, "10:00", "6:00 /km")
    assert (lap.avg_hr, lap.max_hr, lap.trigger) == (145, 150, "time")
    assert result.history == []
    assert (result.profile.hr_max_bpm, result.profile.aerobic_ceiling_bpm) == (200, 150)


def test_the_analysis_has_the_numbers_of_the_activity_and_progress_pages(
    engine: Engine,
) -> None:
    for days_before in (12, 8, 4):  # 3 runs in the 4 weeks: the average exists
        add_run(engine, DAY - timedelta(days=days_before), hr=150 - days_before)
    run_id = add_run(engine, DAY)

    analysis = activity_context(engine, run_id).analysis
    with Session(engine) as session:
        page = get_activity_analysis(session, run_id, PARAMS)
        progress = get_ef_series(session, FROM, TO, PARAMS)

    assert page is not None and page.portion is not None and page.ef is not None
    (point,) = [p for p in progress.points if p.activity_id == run_id]
    assert point.trend_ef is not None
    assert analysis.analysable is True
    assert (analysis.portion_first_lap, analysis.portion_last_lap) == (2, 5)
    assert (analysis.portion_km, analysis.portion_min) == (6.7, 40)
    assert analysis.ef == round(page.ef, 2) == 1.15
    assert analysis.decoupling_pct == 0.0
    assert analysis.decoupling_verdict == DecouplingVerdict.STABLE
    assert (analysis.flags, analysis.reliability) == ([], Reliability.HIGH)
    assert analysis.hr_above_ceiling_bpm == -5
    assert analysis.avg_4w == round(point.trend_ef, 2)
    assert analysis.ef_vs_avg_4w is not None


def test_a_race_has_no_ef_and_says_why(engine: Engine) -> None:
    for days_before in (12, 8, 4):
        add_run(engine, DAY - timedelta(days=days_before))
    race = add_run(engine, DAY)
    label(engine, race, ["race"])

    analysis = activity_context(engine, race).analysis

    assert analysis.analysable is False
    assert analysis.reasons == [Reason.EXCLUDED_BY_LABEL]
    assert (analysis.ef, analysis.reliability) == (None, None)
    assert (analysis.avg_4w, analysis.ef_vs_avg_4w, analysis.hr_above_ceiling_bpm) == (
        None,
        None,
        None,
    )
