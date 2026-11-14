"""Unit tests for the runner's profile service (F9: HR max).

Real in-memory database: the service is thin, what matters is what it stores and reads.
"""

from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.analytics.models import HrMaxProfile
from coach.analytics.services import profile
from coach.db.engine import make_engine
from coach.db.tables import ActivityRow, Base


@pytest.fixture
def engine() -> Engine:
    engine = make_engine(Path(":memory:"))
    Base.metadata.create_all(engine)
    return engine


def add_run_with_watch_hr_max(engine: Engine, watch_hr_max: int) -> None:
    """One run of 2026-11-05 (only the columns the profile reads matter)."""
    start = datetime(2026, 11, 5, 7, 0, tzinfo=UTC)
    with Session(engine) as session, session.begin():
        session.add(
            ActivityRow(
                source="garmin",
                external_id="1",
                sha256="a",
                device_serial=None,
                time_created=start,
                sport="running",
                sub_sport=None,
                name=None,
                start_time_utc=start,
                start_time_local=datetime(2026, 11, 5, 8, 0),
                local_date=date(2026, 11, 5),
                iso_year=2026,
                iso_week=45,
                year=2026,
                month=11,
                distance_m=5000.0,
                timer_time_s=1800.0,
                elapsed_time_s=1800.0,
                avg_speed_mps=None,
                avg_hr=None,
                max_hr=None,
                watch_hr_max=watch_hr_max,
            )
        )


def read_profile(engine: Engine) -> HrMaxProfile:
    with Session(engine) as session:
        return profile.get_hr_max_profile(session)


def test_empty_database_gives_an_empty_profile(engine: Engine) -> None:
    assert read_profile(engine) == HrMaxProfile(
        entered_bpm=None, latest_watch_bpm=None, latest_watch_date=None
    )


def test_profile_gives_both_the_entered_and_the_watch_values(engine: Engine) -> None:
    """Data only: the service does not choose between them (the analysis will)."""
    add_run_with_watch_hr_max(engine, 190)
    with Session(engine) as session, session.begin():
        profile.set_hr_max(session, 182)

    assert read_profile(engine) == HrMaxProfile(
        entered_bpm=182, latest_watch_bpm=190, latest_watch_date=date(2026, 11, 5)
    )


def test_clear_hr_max_forgets_the_entered_value(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        profile.set_hr_max(session, 182)
    with Session(engine) as session, session.begin():
        profile.clear_hr_max(session)

    assert read_profile(engine).entered_bpm is None


def test_clear_hr_max_without_any_value_is_harmless(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        profile.clear_hr_max(session)

    assert read_profile(engine).entered_bpm is None


@pytest.mark.parametrize("bpm", [profile.HR_MAX_MIN_BPM, profile.HR_MAX_MAX_BPM])
def test_set_hr_max_accepts_the_bounds(engine: Engine, bpm: int) -> None:
    with Session(engine) as session, session.begin():
        profile.set_hr_max(session, bpm)

    assert read_profile(engine).entered_bpm == bpm


@pytest.mark.parametrize("bpm", [profile.HR_MAX_MIN_BPM - 1, profile.HR_MAX_MAX_BPM + 1])
def test_set_hr_max_refuses_a_value_outside_the_range(engine: Engine, bpm: int) -> None:
    with pytest.raises(ValueError), Session(engine) as session, session.begin():
        profile.set_hr_max(session, bpm)

    assert read_profile(engine).entered_bpm is None  # nothing stored
