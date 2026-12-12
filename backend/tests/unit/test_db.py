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
from coach.db.tables import (
    ActivityAnnotationRow,
    ActivityRow,
    Base,
    LapRow,
    RecordRow,
    UserProfileRow,
)
from coach.domain.models import Lap, ParsedActivity, Record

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
    """ParsedActivity with two laps and two points; only the fields under test vary.

    The second point has no measure at all (stored as NULL), in a second timer segment.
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
        )
        for i in (1, 2)
    )
    records = (
        Record(
            index=1,
            lap_index=1,
            time_utc=START_UTC,
            timer_segment=1,
            heart_rate=150,
            speed_mps=3.3,
            distance_m=0.0,
        ),
        Record(
            index=2,
            lap_index=2,
            time_utc=START_UTC + timedelta(minutes=7),
            timer_segment=2,
            heart_rate=None,
            speed_mps=None,
            distance_m=None,
        ),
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
        records=records,
        skipped_records=0,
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


def test_deleting_an_activity_deletes_its_laps_and_points(engine: Engine) -> None:
    """ON DELETE CASCADE, which works only because make_engine turns foreign keys on."""
    insert(engine, make_activity())

    with Session(engine) as session, session.begin():
        session.execute(delete(ActivityRow))  # plain SQL DELETE, like a rebuild would do

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(LapRow)) == 0
        assert session.scalar(select(func.count()).select_from(RecordRow)) == 0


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


def test_point_of_an_unknown_activity_is_refused(engine: Engine) -> None:
    with pytest.raises(IntegrityError):
        with Session(engine) as session, session.begin():
            session.add(
                RecordRow(activity_id=999, record_index=1, time_utc=START_UTC, timer_segment=1)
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


def test_points_are_stored_with_their_activity_as_found(engine: Engine) -> None:
    """Every field read back unchanged: instants aware in UTC, missing measures as None."""
    activity = make_activity()
    insert(engine, activity)

    with Session(engine) as session:
        rows = session.scalars(select(ActivityRow)).one().records
        stored = tuple(
            Record(
                index=row.record_index,
                lap_index=row.lap_index,
                time_utc=row.time_utc,
                timer_segment=row.timer_segment,
                heart_rate=row.heart_rate,
                speed_mps=row.speed_mps,
                distance_m=row.distance_m,
            )
            for row in rows
        )
        assert stored == activity.records
        assert rows[0].time_utc.tzinfo is UTC


def ids_by_external_id(engine: Engine) -> dict[str, int]:
    with Session(engine) as session:
        rows = session.execute(select(ActivityRow.external_id, ActivityRow.id))
        return {external_id: run_id for external_id, run_id in rows}


def test_records_by_activity_gives_the_points_of_each_run_in_time_order(engine: Engine) -> None:
    """Points inserted in reverse order come back sorted by record_index, run by run."""
    first = make_activity()
    insert(engine, replace(first, records=first.records[::-1]), external_id="1", sha256="a")
    insert(engine, make_activity(device_serial=456), external_id="2", sha256="b")
    ids = ids_by_external_id(engine)

    with Session(engine) as session:
        points = repositories.records_by_activity(session, [ids["1"], ids["2"]])
        indexes = {key: [row.record_index for row in rows] for key, rows in points.items()}

    assert indexes == {ids["1"]: [1, 2], ids["2"]: [1, 2]}


def test_records_by_activity_gives_an_empty_list_for_a_run_without_points(
    engine: Engine,
) -> None:
    insert(engine, replace(make_activity(), records=()))
    run_id = ids_by_external_id(engine)["1"]

    with Session(engine) as session:
        assert repositories.records_by_activity(session, [run_id]) == {run_id: []}


def test_records_by_activity_leaves_out_the_runs_not_asked_for(engine: Engine) -> None:
    insert(engine, make_activity(), external_id="1", sha256="a")
    insert(engine, make_activity(device_serial=456), external_id="2", sha256="b")
    ids = ids_by_external_id(engine)

    with Session(engine) as session:
        points = repositories.records_by_activity(session, [ids["2"]])

    assert list(points) == [ids["2"]]
    assert all(row.activity_id == ids["2"] for row in points[ids["2"]])


def test_records_by_activity_of_no_run_is_empty(engine: Engine) -> None:
    with Session(engine) as session:
        assert repositories.records_by_activity(session, []) == {}


def test_elevation_and_watch_hr_max_are_stored(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        repositories.insert_activity(
            session,
            "garmin",
            "1",
            "a",
            "Run",
            make_activity(),
            elevation_gain_m=26.0,
            elevation_loss_m=25.5,
        )

    with Session(engine) as session:
        row = session.scalars(select(ActivityRow)).one()
        assert row.watch_hr_max == 190
        assert (row.elevation_gain_m, row.elevation_loss_m) == (26.0, 25.5)


def test_an_unknown_elevation_stays_none(engine: Engine) -> None:
    """Without a corrected elevation (the default): read back as None (NULL), never as 0."""
    insert(engine, make_activity())

    with Session(engine) as session:
        row = session.scalars(select(ActivityRow)).one()
        assert (row.elevation_gain_m, row.elevation_loss_m) == (None, None)


def test_delete_all_activities_empties_activities_laps_and_points(engine: Engine) -> None:
    """One bulk DELETE: the laps and points go through the database cascade."""
    insert(engine, make_activity(), external_id="1", sha256="a")
    insert(engine, make_activity(device_serial=456), external_id="2", sha256="b")

    with Session(engine) as session, session.begin():
        deleted = repositories.delete_all_activities(session)

    assert deleted == 2
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(ActivityRow)) == 0
        assert session.scalar(select(func.count()).select_from(LapRow)) == 0
        assert session.scalar(select(func.count()).select_from(RecordRow)) == 0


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


# ---- labels (F10) ----


@pytest.fixture
def catalogue_engine() -> Engine:
    """In-memory database built by the migrations: the label catalogue is filled."""
    engine = make_engine(Path(":memory:"))
    upgrade_schema(engine)
    return engine


def set_labels(engine: Engine, external_id: str, codes: list[str]) -> None:
    with Session(engine) as session, session.begin():
        repositories.replace_activity_labels(session, "garmin", external_id, codes)


def labels_of(engine: Engine, external_id: str) -> list[str]:
    with Session(engine) as session:
        query = select(ActivityRow.id).where(ActivityRow.external_id == external_id)
        activity_id = session.scalars(query).one()
        labels = repositories.labels_by_activity(session, [activity_id]).get(activity_id, [])
        return [label.code for label in labels]


def filtered(engine: Engine, labels: list[str], unlabelled: bool) -> list[str]:
    """external_id of the runs of October 2026 kept by the label filter."""
    with Session(engine) as session:
        rows = repositories.list_activities_between(
            session, date(2026, 10, 1), date(2026, 10, 31), labels=labels, unlabelled=unlabelled
        )
        return sorted(row.external_id for row in rows)


def test_migration_fills_the_catalogue_of_science_md_in_display_order(
    catalogue_engine: Engine,
) -> None:
    with Session(catalogue_engine) as session:
        labels = repositories.list_labels(session)

    assert [(label.code, label.family) for label in labels] == [
        ("easy", "aerobic"),
        ("recovery", "aerobic"),
        ("long", "aerobic"),
        ("tempo", "non_aerobic"),
        ("intervals", "non_aerobic"),
        ("hills", "non_aerobic"),
        ("fartlek", "non_aerobic"),
        ("progression", "non_aerobic"),
        ("race_pace", "non_aerobic"),
        ("race", "non_aerobic"),
        ("trail", "context"),
        ("track", "context"),
        ("treadmill", "context"),
        ("strides", "context"),
        ("commute", "context"),
    ]
    assert [label.display_order for label in labels] == list(range(1, 16))


def test_replace_activity_labels_replaces_the_whole_set(catalogue_engine: Engine) -> None:
    insert(catalogue_engine, make_activity())
    set_labels(catalogue_engine, "1", ["easy", "long"])

    set_labels(catalogue_engine, "1", ["long", "race"])  # easy removed, race added

    assert labels_of(catalogue_engine, "1") == ["long", "race"]


def test_labels_by_activity_is_in_display_order_and_omits_runs_without_label(
    catalogue_engine: Engine,
) -> None:
    insert(catalogue_engine, make_activity(), external_id="1", sha256="a")
    insert(catalogue_engine, make_activity(device_serial=456), external_id="2", sha256="b")
    set_labels(catalogue_engine, "1", ["treadmill", "easy"])

    with Session(catalogue_engine) as session:
        ids = list(session.scalars(select(ActivityRow.id).order_by(ActivityRow.external_id)))
        result = repositories.labels_by_activity(session, ids)

        assert list(result) == [ids[0]]  # run 2 has no label: absent
        assert [label.code for label in result[ids[0]]] == ["easy", "treadmill"]


def test_a_label_missing_from_the_catalogue_is_refused(catalogue_engine: Engine) -> None:
    insert(catalogue_engine, make_activity())

    with pytest.raises(IntegrityError):
        set_labels(catalogue_engine, "1", ["unknown"])


@pytest.mark.parametrize(
    ("labels", "unlabelled", "expected"),
    [
        ([], False, ["a", "b", "c"]),  # no filter: every run
        (["easy"], False, ["a"]),
        (["easy", "race"], False, ["a", "b"]),  # "or": one of the labels is enough
        ([], True, ["c"]),
        (["easy"], True, ["a", "c"]),
        (["tempo"], False, []),
    ],
)
def test_label_filter_keeps_runs_with_one_of_the_labels_or_without_any(
    catalogue_engine: Engine, labels: list[str], unlabelled: bool, expected: list[str]
) -> None:
    insert(catalogue_engine, make_activity(device_serial=1), external_id="a", sha256="a")
    insert(catalogue_engine, make_activity(device_serial=2), external_id="b", sha256="b")
    insert(catalogue_engine, make_activity(device_serial=3), external_id="c", sha256="c")
    set_labels(catalogue_engine, "a", ["easy", "long"])
    set_labels(catalogue_engine, "b", ["race"])

    assert filtered(catalogue_engine, labels, unlabelled) == expected


def test_a_run_with_several_matching_labels_is_listed_once(catalogue_engine: Engine) -> None:
    insert(catalogue_engine, make_activity())
    set_labels(catalogue_engine, "1", ["easy", "long"])

    assert filtered(catalogue_engine, ["easy", "long"], False) == ["1"]


def test_delete_all_activities_keeps_the_labels(catalogue_engine: Engine) -> None:
    insert(catalogue_engine, make_activity())
    set_labels(catalogue_engine, "1", ["easy"])

    with Session(catalogue_engine) as session, session.begin():
        repositories.delete_all_activities(session)

    with Session(catalogue_engine) as session:
        assert session.scalar(select(func.count()).select_from(ActivityAnnotationRow)) == 1
