"""Unit tests for the database layer: column types, constraints, queries and migrations.

Each test uses a fresh in-memory SQLite database, built with Base.metadata.create_all
(fast). One test checks that the Alembic migrations build exactly the same schema.
"""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from coach.db import repositories
from coach.db.engine import make_engine, upgrade_schema
from coach.db.tables import ActivityRow, Base, LapRow, UserProfileRow
from coach.domain.models import Lap, ParsedActivity

START_UTC = datetime(2026, 10, 18, 22, 30, tzinfo=UTC)  # Sunday 22:30 UTC = Monday 00:30 Paris


@pytest.fixture
def engine() -> Engine:
    """Fresh in-memory database with every table (foreign keys on, through make_engine)."""
    engine = make_engine(Path(":memory:"))
    Base.metadata.create_all(engine)
    return engine


def make_activity(
    start_time_local: datetime = datetime(2026, 10, 19, 0, 30),
    device_serial: int | None = 123,
) -> ParsedActivity:
    """ParsedActivity with two laps; only the fields under test vary.

    Lap 1 has an elevation, lap 2 has none (None, as the parser gives for a missing value).
    """
    laps = tuple(
        Lap(
            index=i,
            start_time_utc=START_UTC + timedelta(minutes=5 * (i - 1)),
            end_time_utc=START_UTC + timedelta(minutes=5 * i),
            distance_m=1000.0,
            timer_time_s=300.0,
            elapsed_time_s=300.0,
            avg_speed_mps=3.33,
            avg_hr=150,
            max_hr=160,
            trigger="distance",
            ascent_m=12.0 if i == 1 else None,
            descent_m=8.0 if i == 1 else None,
        )
        for i in (1, 2)
    )
    return ParsedActivity(
        device_serial=device_serial,
        time_created=START_UTC,
        sport="running",
        sub_sport="generic",
        start_time_utc=START_UTC,
        start_time_local=start_time_local,
        distance_m=2000.0,
        timer_time_s=600.0,
        elapsed_time_s=610.0,
        avg_speed_mps=3.33,
        avg_hr=150,
        max_hr=160,
        watch_hr_max=190,
        laps=laps,
    )


def insert(engine: Engine, activity: ParsedActivity, external_id: str = "1", sha256: str = "a"):
    """Insert one activity in its own transaction (like `coach process` does)."""
    with Session(engine) as session, session.begin():
        repositories.insert_activity(session, "garmin", external_id, sha256, "Run", activity)


# ---- UTCDateTime ----


def test_utc_datetimes_are_read_back_aware_in_utc(engine: Engine) -> None:
    """Spec: datetimes read from the database are aware, in UTC (SQLite alone loses it)."""
    insert(engine, make_activity())

    with Session(engine) as session:
        row = session.scalars(select(ActivityRow)).one()
        assert row.start_time_utc == START_UTC
        assert row.start_time_utc.tzinfo is UTC
        assert row.laps[0].end_time_utc.tzinfo is UTC
        assert row.start_time_local.tzinfo is None  # wall-clock time stays naive


def test_utc_datetime_in_another_timezone_is_converted_to_utc(engine: Engine) -> None:
    paris_summer = timezone(timedelta(hours=2))
    with Session(engine) as session, session.begin():
        row = repositories.insert_activity(session, "garmin", "1", "a", None, make_activity())
        row.time_created = datetime(2026, 10, 19, 0, 30, tzinfo=paris_summer)

    with Session(engine) as session:
        assert session.scalars(select(ActivityRow)).one().time_created == START_UTC


def test_naive_datetime_is_refused_in_a_utc_column(engine: Engine) -> None:
    """A naive datetime is ambiguous (UTC or local?): refused rather than stored wrong."""
    with pytest.raises(StatementError, match="timezone-aware"):  # wraps the ValueError
        with Session(engine) as session, session.begin():
            row = repositories.insert_activity(session, "garmin", "1", "a", None, make_activity())
            row.start_time_utc = datetime(2026, 10, 18, 22, 30)


# ---- constraints ----


def test_deleting_an_activity_deletes_its_laps(engine: Engine) -> None:
    """ON DELETE CASCADE, which works only because make_engine turns foreign keys on."""
    insert(engine, make_activity())

    with Session(engine) as session, session.begin():
        session.execute(delete(ActivityRow))  # plain SQL DELETE, like a rebuild would do

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(LapRow)) == 0


def test_lap_of_an_unknown_activity_is_refused(engine: Engine) -> None:
    with pytest.raises(IntegrityError):
        with Session(engine) as session, session.begin():
            session.add(
                LapRow(
                    activity_id=999,
                    lap_index=1,
                    start_time_utc=START_UTC,
                    end_time_utc=START_UTC,
                    distance_m=1.0,
                    timer_time_s=1.0,
                    elapsed_time_s=1.0,
                )
            )


def test_same_source_and_external_id_cannot_be_stored_twice(engine: Engine) -> None:
    insert(engine, make_activity(), external_id="1", sha256="a")

    with pytest.raises(IntegrityError):
        insert(engine, make_activity(device_serial=456), external_id="1", sha256="b")


# ---- repositories ----


def test_is_processed(engine: Engine) -> None:
    insert(engine, make_activity(), external_id="1")

    with Session(engine) as session:
        assert repositories.is_processed(session, "garmin", "1")
        assert not repositories.is_processed(session, "garmin", "2")
        assert not repositories.is_processed(session, "demo", "1")


def test_find_duplicate_by_watch_and_creation_time(engine: Engine) -> None:
    insert(engine, make_activity(device_serial=123), external_id="1", sha256="a")

    with Session(engine) as session:
        duplicate = repositories.find_duplicate(session, make_activity(device_serial=123), "b")
        assert duplicate is not None
        assert duplicate.external_id == "1"
        assert repositories.find_duplicate(session, make_activity(device_serial=456), "b") is None


def test_find_duplicate_by_file_hash_when_no_serial_number(engine: Engine) -> None:
    insert(engine, make_activity(device_serial=None), sha256="same-bytes")

    with Session(engine) as session:
        no_serial = make_activity(device_serial=None)
        assert repositories.find_duplicate(session, no_serial, "same-bytes") is not None
        assert repositories.find_duplicate(session, no_serial, "other-bytes") is None


def test_aggregation_keys_use_local_date_just_after_midnight(engine: Engine) -> None:
    """Spec: Monday 00:30 local (Sunday in UTC) is stored on Monday, ISO week 43."""
    insert(engine, make_activity(start_time_local=datetime(2026, 10, 19, 0, 30)))

    with Session(engine) as session:
        row = session.scalars(select(ActivityRow)).one()
        assert row.local_date == date(2026, 10, 19)
        assert (row.iso_year, row.iso_week, row.year, row.month) == (2026, 43, 2026, 10)


def test_aggregation_keys_on_december_31_in_iso_week_1(engine: Engine) -> None:
    """Spec: 31/12/2025 is ISO week 1 of 2026, but civil year 2025, month 12."""
    insert(engine, make_activity(start_time_local=datetime(2025, 12, 31, 18, 59)))

    with Session(engine) as session:
        row = session.scalars(select(ActivityRow)).one()
        assert (row.iso_year, row.iso_week, row.year, row.month) == (2026, 1, 2025, 12)


def test_laps_are_stored_with_their_activity_in_order(engine: Engine) -> None:
    insert(engine, make_activity())

    with Session(engine) as session:
        row = session.scalars(select(ActivityRow)).one()
        assert [lap.lap_index for lap in row.laps] == [1, 2]
        assert row.name == "Run"


def test_elevation_and_watch_hr_max_are_stored_and_none_stays_none(engine: Engine) -> None:
    """A missing elevation is read back as None (NULL), never as 0."""
    insert(engine, make_activity())

    with Session(engine) as session:
        row = session.scalars(select(ActivityRow)).one()
        assert row.watch_hr_max == 190
        assert [(lap.ascent_m, lap.descent_m) for lap in row.laps] == [(12.0, 8.0), (None, None)]


def test_delete_all_activities_empties_activities_and_laps(engine: Engine) -> None:
    insert(engine, make_activity(), external_id="1", sha256="a")
    insert(engine, make_activity(device_serial=456), external_id="2", sha256="b")

    with Session(engine) as session, session.begin():
        deleted = repositories.delete_all_activities(session)

    assert deleted == 2
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(ActivityRow)) == 0
        assert session.scalar(select(func.count()).select_from(LapRow)) == 0


# ---- migrations ----


def test_alembic_migrations_build_the_same_schema_as_tables_py(tmp_path: Path) -> None:
    """Guards against a change in tables.py without its migration (or the reverse)."""
    engine = make_engine(tmp_path / "coach.db")
    upgrade_schema(engine)

    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)

    assert differences == []


def test_upgrade_schema_twice_is_harmless(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "coach.db")
    upgrade_schema(engine)
    insert(engine, make_activity())

    upgrade_schema(engine)  # every `coach process` calls it: must not touch existing data

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(ActivityRow)) == 1


# ---- user profile (F9: entered HR max) ----


def test_entered_hr_max_is_none_when_never_entered(engine: Engine) -> None:
    with Session(engine) as session:
        assert repositories.get_entered_hr_max(session) is None


def test_entered_hr_max_is_stored_replaced_and_cleared_in_a_single_row(engine: Engine) -> None:
    for value in (182, 185, None):  # create the row, update it, clear it
        with Session(engine) as session, session.begin():
            repositories.set_entered_hr_max(session, value)
        with Session(engine) as session:
            assert repositories.get_entered_hr_max(session) == value
            assert session.scalar(select(func.count()).select_from(UserProfileRow)) == 1


def test_user_profile_refuses_a_second_row(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        repositories.set_entered_hr_max(session, 182)

    with pytest.raises(IntegrityError), Session(engine) as session, session.begin():
        session.add(UserProfileRow(id=2, hr_max=190))  # CHECK (id = 1)


def test_latest_watch_hr_max_comes_from_the_most_recent_run_that_has_one(engine: Engine) -> None:
    older = replace(make_activity(), watch_hr_max=185)
    newer = replace(
        make_activity(start_time_local=datetime(2026, 10, 26, 0, 30)),
        start_time_utc=START_UTC + timedelta(weeks=1),
        time_created=START_UTC + timedelta(weeks=1),
        watch_hr_max=190,
    )
    newest_without_value = replace(
        make_activity(start_time_local=datetime(2026, 11, 2, 0, 30)),
        start_time_utc=START_UTC + timedelta(weeks=2),
        time_created=START_UTC + timedelta(weeks=2),
        watch_hr_max=None,
    )
    insert(engine, older, external_id="1", sha256="a")
    insert(engine, newer, external_id="2", sha256="b")
    insert(engine, newest_without_value, external_id="3", sha256="c")

    with Session(engine) as session:
        assert repositories.latest_watch_hr_max(session) == (190, date(2026, 10, 26))


def test_latest_watch_hr_max_is_none_without_any_run(engine: Engine) -> None:
    with Session(engine) as session:
        assert repositories.latest_watch_hr_max(session) is None
