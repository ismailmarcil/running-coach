"""Unit tests for the EF service of one run (F9, analytics/analysis.py): database ->
ef-1 -> read models.

Hand-built runs in an in-memory database (stored_runs.py). The rules of ef-1 themselves
are tested in test_ef.py; here, what matters is what the service reads, chooses and
returns. The EF over a period is tested in test_progress.py.
"""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session
from stored_runs import FROM, LAP_S, WATCH_HR_MAX, add_run, ef_at, label, new_engine

from coach.analytics import profile
from coach.analytics.analysis import get_activity_analysis
from coach.analytics.ef import DecouplingVerdict, Flag, Reason, Reliability
from coach.analytics.models import ActivityAnalysis
from coach.analytics.parameters import DEFAULT_PARAMETERS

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


# --- Labels (F10) ---------------------------------------------------------------------------


def test_an_intervals_run_is_excluded_by_its_label(engine: Engine) -> None:
    run_id = add_run(engine, FROM)  # steady and aerobic: analysable without its label
    label(engine, run_id, ["intervals"])

    result = analysis_of(engine, run_id)

    assert result is not None
    assert not result.analysable
    assert result.reasons == [Reason.EXCLUDED_BY_LABEL]
    assert result.ef is None


def test_an_easy_run_above_the_ceiling_is_analysed(engine: Engine) -> None:
    unlabelled = add_run(engine, FROM, hr=170)  # ceiling 150: no usable lap
    easy = add_run(engine, FROM + timedelta(days=1), hr=170)
    label(engine, easy, ["easy"])

    without_label = analysis_of(engine, unlabelled)
    with_label = analysis_of(engine, easy)

    assert without_label is not None and not without_label.analysable
    assert with_label is not None
    assert with_label.analysable
    assert with_label.ef == pytest.approx(ef_at(170))
