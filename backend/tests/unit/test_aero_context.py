"""Unit tests for the context of Aero on the EF card (aero/context.py).

The values themselves are computed and tested in analytics (test_progress.py): here,
what matters is that the context copies them, with the rounding and formats of the spec,
and gives the same numbers as the Progress page (/analysis/ef).
"""

from datetime import timedelta

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.aero.context import build_ef_context, format_pace
from coach.aero.models import EfCoachContext
from coach.analytics.science.ef import Reason
from coach.analytics.science.parameters import DEFAULT_PARAMETERS
from coach.analytics.science.trends import TrendVerdict
from coach.analytics.services.progress import HrMaxSource, get_ef_series
from stored_runs import EASY, FROM, LAP_S, TO, add_run, label, new_engine

PARAMS = DEFAULT_PARAMETERS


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
