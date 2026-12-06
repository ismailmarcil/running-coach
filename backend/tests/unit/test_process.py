"""Unit tests for the process step (raw zone -> parser -> database).

The raw zone is built in `tmp_path` from the real fixtures; the database is in memory.
These tests cover the acceptance criteria of the spec (F3, and step 3a for the points).
"""

import json
import shutil
from datetime import UTC
from pathlib import Path

import pytest
from sqlalchemy import Engine, delete, func, select, update
from sqlalchemy.orm import Session

from coach.db import repositories
from coach.db.engine import make_engine, upgrade_schema
from coach.db.tables import ActivityRow, Base, LapRow, RecordRow
from coach.ingestion import process as process_module
from coach.ingestion.process import corrected_elevation, process
from coach.parsing.errors import NotRunningError
from coach.storage.raw_store import RawStore

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"
FIXTURE_LAPS = {"21405677361": 9, "23012624490": 5, "24725700236": 17}
# Record messages in each FIT; all have a timestamp, so none is skipped.
FIXTURE_RECORDS = {"21405677361": 413, "23012624490": 376, "24725700236": 1756}


def new_engine() -> Engine:
    engine = make_engine(Path(":memory:"))
    Base.metadata.create_all(engine)
    return engine


def add_raw_fit(raw_root: Path, source: str, external_id: str, data: bytes) -> None:
    """Drop a FIT into the raw zone, as `coach sync` (or a future upload) would."""
    fit_dir = raw_root / source / "fit"
    fit_dir.mkdir(parents=True, exist_ok=True)
    (fit_dir / f"{external_id}.fit").write_bytes(data)


@pytest.fixture
def raw_root(tmp_path: Path) -> Path:
    """Raw zone with the 3 real fixtures under the `garmin` source."""
    root = tmp_path / "raw"
    for activity_id in FIXTURE_LAPS:
        add_raw_fit(root, "garmin", activity_id, (FIXTURES_DIR / f"{activity_id}.fit").read_bytes())
    return root


def stored_content(engine: Engine) -> list[tuple]:
    """Activities, their laps and their points as plain values (ids excluded: they may
    change)."""
    with Session(engine) as session:
        rows = session.scalars(select(ActivityRow).order_by(ActivityRow.external_id))
        return [
            (
                row.source,
                row.external_id,
                row.distance_m,
                row.iso_week,
                row.watch_hr_max,
                row.elevation_gain_m,
                row.elevation_loss_m,
                [(lap.lap_index, lap.distance_m) for lap in row.laps],
                [
                    (
                        record.record_index,
                        record.lap_index,
                        record.time_utc,
                        record.timer_segment,
                        record.heart_rate,
                        record.speed_mps,
                        record.distance_m,
                    )
                    for record in row.records
                ],
            )
            for row in rows
        ]


# Garmin summary of a run whose elevation Garmin corrected (science.md §7).
CORRECTED = {"isElevationCorrected": True, "elevationGain": 26.0, "elevationLoss": 25.5}


def write_summary(raw_root: Path, external_id: str, summary: dict) -> None:
    """Save a summary JSON next to the FIT, as `coach sync` does."""
    json_dir = raw_root / "garmin" / "json"
    json_dir.mkdir(exist_ok=True)
    (json_dir / f"{external_id}.json").write_text(json.dumps(summary))


def count(engine: Engine, table: type) -> int:
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(table))


def test_process_stores_every_fixture_with_its_laps_and_points(raw_root: Path) -> None:
    engine = new_engine()

    report = process(RawStore(raw_root), engine)

    assert report.deleted == 0  # not a rebuild: nothing removed
    assert report.processed == 3
    assert report.already_present == 0
    assert report.duplicates == ()
    assert report.failed == ()
    assert count(engine, ActivityRow) == 3
    assert count(engine, LapRow) == sum(FIXTURE_LAPS.values())
    assert count(engine, RecordRow) == sum(FIXTURE_RECORDS.values())


def test_second_process_inserts_nothing(raw_root: Path) -> None:
    """Spec: two `coach process` in a row, the second one inserts nothing."""
    engine = new_engine()
    process(RawStore(raw_root), engine)

    report = process(RawStore(raw_root), engine)

    assert report.processed == 0
    assert report.already_present == 3
    assert count(engine, ActivityRow) == 3


def test_rebuilding_the_database_gives_the_same_content(raw_root: Path) -> None:
    """Spec: delete the database and process again -> same activities and same laps."""
    first_engine = new_engine()
    process(RawStore(raw_root), first_engine)

    rebuilt_engine = new_engine()  # a brand new, empty database
    process(RawStore(raw_root), rebuilt_engine)

    assert stored_content(rebuilt_engine) == stored_content(first_engine)


def test_rebuild_in_place_gives_the_same_content(raw_root: Path) -> None:
    """Spec (F9): `coach process --rebuild` gives back the same activities, laps, points."""
    engine = new_engine()
    process(RawStore(raw_root), engine)
    before = stored_content(engine)

    report = process(RawStore(raw_root), engine, rebuild=True)

    assert report.deleted == 3
    assert report.processed == 3  # every file parsed again, none "already present"
    assert report.already_present == 0
    assert stored_content(engine) == before
    assert count(engine, LapRow) == sum(FIXTURE_LAPS.values())  # no lap left over
    assert count(engine, RecordRow) == sum(FIXTURE_RECORDS.values())  # no point left over


def test_rebuild_fills_the_points_of_runs_stored_before_migration_0007(raw_root: Path) -> None:
    """Spec (step 3a): after the rebuild, every run has as many points as its FIT minus
    the skipped ones (none in the fixtures)."""
    engine = new_engine()
    process(RawStore(raw_root), engine)
    with Session(engine) as session, session.begin():  # state right after migration 0007
        session.execute(delete(RecordRow))

    process(RawStore(raw_root), engine, rebuild=True)

    with Session(engine) as session:
        query = (
            select(ActivityRow.external_id, func.count(RecordRow.record_index))
            .join(RecordRow, RecordRow.activity_id == ActivityRow.id)
            .group_by(ActivityRow.external_id)
        )
        assert dict(session.execute(query).all()) == FIXTURE_RECORDS


def test_rebuild_fills_the_fields_added_after_the_runs_were_stored(raw_root: Path) -> None:
    """The real use: runs processed before migrations 0002 and 0005 have NULL in the new
    columns."""
    write_summary(raw_root, "21405677361", CORRECTED)
    engine = new_engine()
    process(RawStore(raw_root), engine)
    with Session(engine) as session, session.begin():  # state right after the migrations
        session.execute(
            update(ActivityRow).values(
                watch_hr_max=None, elevation_gain_m=None, elevation_loss_m=None
            )
        )

    process(RawStore(raw_root), engine, rebuild=True)

    with Session(engine) as session:
        assert session.scalar(select(func.count()).where(ActivityRow.watch_hr_max.is_(None))) == 0
        assert session.scalar(
            select(ActivityRow.elevation_gain_m).where(ActivityRow.external_id == "21405677361")
        ) == pytest.approx(26.0)


def test_rebuild_keeps_the_entered_hr_max(raw_root: Path) -> None:
    """Spec (F9): the entered HR max is user data, kept by `coach process --rebuild`."""
    engine = new_engine()
    process(RawStore(raw_root), engine)
    with Session(engine) as session, session.begin():
        repositories.set_entered_hr_max(session, 182)

    process(RawStore(raw_root), engine, rebuild=True)

    with Session(engine) as session:
        assert repositories.get_entered_hr_max(session) == 182


def test_rebuild_keeps_the_labels_even_when_the_ids_change(raw_root: Path) -> None:
    """Spec (F10): labels survive `coach process --rebuild`, linked by (source, external_id)."""
    engine = make_engine(Path(":memory:"))
    upgrade_schema(engine)  # the label catalogue comes from the migrations
    process(RawStore(raw_root), engine)
    labelled = "24725700236"
    with Session(engine) as session, session.begin():
        old_id = session.scalars(
            select(ActivityRow.id).where(ActivityRow.external_id == labelled)
        ).one()
        repositories.replace_activity_labels(session, "garmin", labelled, ["easy"])
    # One run fewer in the raw zone: the runs processed after it get other ids.
    (raw_root / "garmin" / "fit" / "21405677361.fit").unlink()

    process(RawStore(raw_root), engine, rebuild=True)

    with Session(engine) as session:
        new_id = session.scalars(
            select(ActivityRow.id).where(ActivityRow.external_id == labelled)
        ).one()
        labels = repositories.labels_by_activity(session, [new_id])[new_id]
    assert new_id != old_id  # otherwise the test would not prove anything
    assert [label.code for label in labels] == ["easy"]


def test_same_run_under_two_identities_is_stored_once(raw_root: Path) -> None:
    """Spec: the same run arrived from two sources is inserted only once."""
    same_bytes = (FIXTURES_DIR / "23012624490.fit").read_bytes()
    add_raw_fit(raw_root, "demo", "copy", same_bytes)
    engine = new_engine()

    report = process(RawStore(raw_root), engine)

    assert report.processed == 3
    assert len(report.duplicates) == 1
    assert count(engine, ActivityRow) == 3


def test_unreadable_file_is_reported_and_others_are_processed(raw_root: Path) -> None:
    """Spec: an unreadable file is reported without blocking the others."""
    add_raw_fit(raw_root, "garmin", "broken", b"not a FIT file")

    report = process(RawStore(raw_root), new_engine())

    assert report.processed == 3
    assert [label for label, _reason in report.failed] == ["garmin/broken"]


def test_not_a_run_is_reported_and_others_are_processed(
    raw_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No cycling fixture: the parser is wrapped to reject one of the real files."""
    real_parse_fit = process_module.parse_fit

    def parse_fit_rejecting_one(data: bytes):
        if data == (raw_root / "garmin" / "fit" / "24725700236.fit").read_bytes():
            raise NotRunningError("Not a run: sport=cycling")
        return real_parse_fit(data)

    monkeypatch.setattr(process_module, "parse_fit", parse_fit_rejecting_one)

    report = process(RawStore(raw_root), new_engine())

    assert report.processed == 2
    assert report.failed == (("garmin/24725700236", "Not a run: sport=cycling"),)


def test_error_during_insert_leaves_neither_the_activity_nor_its_laps_nor_its_points(
    raw_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec: one transaction per activity. The rows are really sent to SQLite (flush),
    then an error occurs before the commit: everything must be rolled back."""
    real_insert = repositories.insert_activity

    def insert_then_crash(session: Session, *args, **kwargs):
        real_insert(session, *args, **kwargs)
        session.flush()  # the activity, laps and points are now written in the transaction
        raise RuntimeError("crash before commit")

    monkeypatch.setattr(repositories, "insert_activity", insert_then_crash)
    engine = new_engine()

    with pytest.raises(RuntimeError, match="crash before commit"):
        process(RawStore(raw_root), engine)

    assert count(engine, ActivityRow) == 0
    assert count(engine, LapRow) == 0
    assert count(engine, RecordRow) == 0


def test_name_comes_from_the_garmin_json_when_present(raw_root: Path) -> None:
    json_dir = raw_root / "garmin" / "json"
    json_dir.mkdir()
    (json_dir / "21405677361.json").write_text(json.dumps({"activityName": "Rabat Course à pied"}))
    engine = new_engine()

    process(RawStore(raw_root), engine)

    with Session(engine) as session:
        names = dict(session.execute(select(ActivityRow.external_id, ActivityRow.name)).all())
    assert names == {"21405677361": "Rabat Course à pied", "23012624490": None, "24725700236": None}


def test_dates_read_back_from_the_database_are_aware_utc(raw_root: Path) -> None:
    engine = new_engine()
    process(RawStore(raw_root), engine)

    with Session(engine) as session:
        for row in session.scalars(select(ActivityRow)):
            assert row.start_time_utc.tzinfo is UTC
            assert row.time_created.tzinfo is UTC
            assert all(lap.start_time_utc.tzinfo is UTC for lap in row.laps)


def test_december_31_fixture_is_stored_in_iso_week_1_of_next_year(raw_root: Path) -> None:
    engine = new_engine()
    process(RawStore(raw_root), engine)

    with Session(engine) as session:
        row = session.scalars(
            select(ActivityRow).where(ActivityRow.external_id == "21405677361")
        ).one()
    assert (row.iso_year, row.iso_week, row.year, row.month) == (2026, 1, 2025, 12)


def test_empty_raw_zone_processes_nothing(tmp_path: Path) -> None:
    report = process(RawStore(tmp_path / "raw"), new_engine())

    assert (report.processed, report.already_present) == (0, 0)


def test_raw_files_are_never_modified(raw_root: Path, tmp_path: Path) -> None:
    """The raw zone is the source of truth: processing only reads it."""
    snapshot = tmp_path / "snapshot"
    shutil.copytree(raw_root, snapshot)

    process(RawStore(raw_root), new_engine())

    for original in snapshot.rglob("*.fit"):
        assert (raw_root / original.relative_to(snapshot)).read_bytes() == original.read_bytes()


# ---- Elevation corrected by Garmin (science.md §7) ----


@pytest.mark.parametrize(
    ("summary", "expected"),
    [
        (CORRECTED, (26.0, 25.5)),
        ({**CORRECTED, "elevationGain": 0}, (0.0, 25.5)),  # 0 is a value: kept, as a float
        ({**CORRECTED, "isElevationCorrected": False}, (None, None)),  # the watch's values
        ({"elevationGain": 26.0, "elevationLoss": 25.5}, (None, None)),  # flag missing
        ({**CORRECTED, "elevationLoss": None}, (None, None)),  # both or neither
        ({}, (None, None)),  # no summary (a FIT without its JSON)
    ],
)
def test_corrected_elevation(summary: dict, expected: tuple[float | None, float | None]) -> None:
    gain, loss = corrected_elevation(summary)

    assert (gain, loss) == expected
    assert gain is None or isinstance(gain, float)


def test_process_stores_the_corrected_elevation_and_none_without_it(raw_root: Path) -> None:
    write_summary(raw_root, "21405677361", CORRECTED)
    write_summary(raw_root, "23012624490", {**CORRECTED, "isElevationCorrected": False})
    engine = new_engine()  # 24725700236 has no summary at all

    process(RawStore(raw_root), engine)

    with Session(engine) as session:
        rows = session.scalars(select(ActivityRow).order_by(ActivityRow.external_id))
        assert [(r.elevation_gain_m, r.elevation_loss_m) for r in rows] == [
            (26.0, 25.5),
            (None, None),
            (None, None),
        ]
