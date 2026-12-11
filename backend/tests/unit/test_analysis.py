"""Unit tests for the EF service of one run (F9, analytics/services/analysis.py): database ->
ef-1 -> read models.

Hand-built runs in an in-memory database (stored_runs.py). The rules of ef-1 themselves
are tested in test_ef.py; here, what matters is what the service reads, chooses and
returns. The EF over a period is tested in test_progress.py.
"""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.analytics.models import ActivityAnalysis
from coach.analytics.science.common.parameters import DEFAULT_PARAMETERS
from coach.analytics.science.ef.ef import DecouplingVerdict, Flag, Reason, Reliability
from coach.analytics.services import profile
from coach.analytics.services.analysis import get_activity_analysis
from stored_runs import EASY, FROM, LAP_S, WATCH_HR_MAX, add_run, ef_at, label, new_engine

PARAMS = DEFAULT_PARAMETERS


@pytest.fixture
def engine() -> Engine:
    return new_engine()


def analysis_of(engine: Engine, activity_id: int) -> ActivityAnalysis | None:
    with Session(engine) as session:
        return get_activity_analysis(session, activity_id, PARAMS)


# --- One run --------------------------------------------------------------------------------


def test_an_unknown_id_gives_none(engine: Engine) -> None:
    assert analysis_of(engine, 999) is None


def test_a_steady_run_gives_its_ef_and_its_portion_in_local_time(engine: Engine) -> None:
    run_id = add_run(engine, FROM)  # 5 laps of 10 min: lap 1 is the warm-up, removed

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
    assert (result.portion.first_lap, result.portion.last_lap) == (2, 5)
    assert result.portion.start_time_local == datetime(2026, 10, 1, 8, 10)
    assert result.portion.end_time_local == datetime(2026, 10, 1, 8, 50)
    assert result.portion.duration_s == 4 * LAP_S
    assert result.portion.distance_m == pytest.approx(EASY * 4 * LAP_S)
    assert result.portion.first_lap_fraction == 1.0


def test_the_portion_starts_after_the_warm_up_inside_the_first_lap(engine: Engine) -> None:
    # Spec: 35 min in laps of 7 min. Lap 2 (8:07 to 8:14 local) keeps its last 4 min.
    run_id = add_run(engine, FROM, lap_count=5, lap_s=7 * 60)

    result = analysis_of(engine, run_id)

    assert result is not None and result.portion is not None
    assert (result.portion.first_lap, result.portion.last_lap) == (2, 5)
    assert result.portion.start_time_local == datetime(2026, 10, 1, 8, 10)
    assert result.portion.duration_s == pytest.approx(25 * 60)
    assert result.portion.distance_m == pytest.approx(EASY * 25 * 60)
    assert result.portion.first_lap_fraction == pytest.approx(4 / 7)


def test_the_entered_hr_max_wins_over_the_watch(engine: Engine) -> None:
    """145 bpm: aerobic with the watch HR max (ceiling 150), not with 170 entered (127.5)."""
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


# --- Grade (science.md §7) -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("gain", "loss", "flags"),
    [
        (26.0, 26.0, []),  # spec: 26 m corrected on 8.3 km, 0.6 %: not hilly
        (150.0, 150.0, [Flag.HILLY]),  # 3.6 %
        (None, None, [Flag.GRADE_UNKNOWN]),  # no summary, or not corrected
    ],
)
def test_the_grade_comes_from_the_corrected_elevation_of_the_run(
    engine: Engine, gain: float | None, loss: float | None, flags: list[Flag]
) -> None:
    run_id = add_run(engine, FROM, elevation_gain_m=gain, elevation_loss_m=loss)

    result = analysis_of(engine, run_id)

    assert result is not None
    assert result.analysable
    assert result.flags == flags


# --- Labels (F10) ---------------------------------------------------------------------------


def test_an_intervals_run_is_excluded_by_its_label(engine: Engine) -> None:
    run_id = add_run(engine, FROM)  # steady and aerobic: analysable without its label
    label(engine, run_id, ["intervals"])

    result = analysis_of(engine, run_id)

    assert result is not None
    assert not result.analysable
    assert result.reasons == [Reason.EXCLUDED_BY_LABEL]
    assert result.ef is None


def test_an_easy_run_above_the_ceiling_is_analysed_and_flagged(engine: Engine) -> None:
    # Spec: 164 bpm is 82 % of the watch HR max (200); ceiling 150.
    unlabelled = add_run(engine, FROM, hr=164)  # no usable lap
    easy = add_run(engine, FROM + timedelta(days=1), hr=164)
    label(engine, easy, ["easy"])

    without_label = analysis_of(engine, unlabelled)
    with_label = analysis_of(engine, easy)

    assert without_label is not None and not without_label.analysable
    assert with_label is not None
    assert with_label.analysable
    assert with_label.ef == pytest.approx(ef_at(164))
    assert with_label.flags == [Flag.ABOVE_AEROBIC_CEILING]
