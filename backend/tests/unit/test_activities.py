"""Unit tests for the activity card and per-lap detail (F4, analytics/services/activities.py).

Two kinds of tests:
- the pure helpers (local time), without database;
- the services, on an in-memory database filled by `process` from the real fixtures,
  checked against the values shown by Garmin Connect. The database is built by the
  migrations, so the label catalogue (F10) is there.
"""

import json
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from coach.analytics.models import ActivityNeighbour, NeighbourDirection
from coach.analytics.services.activities import (
    ActivityNotFoundError,
    _to_local,
    get_activity_detail,
    get_activity_neighbour,
    list_activity_cards,
)
from coach.analytics.services.labels import set_activity_labels
from coach.db.engine import make_engine, upgrade_schema
from coach.db.tables import ActivityRow
from coach.ingestion.process import process
from coach.storage.raw_store import RawStore

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"
RABAT = "21405677361"  # 31/12/2025 18:59 local, 9 laps, named in the Garmin JSON below
MOROCCO = "23012624490"  # 25/05/2026 22:10 local (UTC+1), 5 laps
PARIS = "24725700236"  # 14/10/2026 18:59 local, 17 laps


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    """In-memory database with the 3 fixtures; only RABAT has a Garmin Connect name."""
    raw_root = tmp_path / "raw"
    fit_dir = raw_root / "garmin" / "fit"
    fit_dir.mkdir(parents=True)
    for activity_id in (RABAT, MOROCCO, PARIS):
        (fit_dir / f"{activity_id}.fit").write_bytes(
            (FIXTURES_DIR / f"{activity_id}.fit").read_bytes()
        )
    json_dir = raw_root / "garmin" / "json"
    json_dir.mkdir()
    (json_dir / f"{RABAT}.json").write_text(json.dumps({"activityName": "Rabat Course à pied"}))

    engine = make_engine(Path(":memory:"))
    upgrade_schema(engine)
    process(RawStore(raw_root), engine)
    return engine


def id_of(engine: Engine, external_id: str) -> int:
    with Session(engine) as session:
        query = select(ActivityRow.id).where(ActivityRow.external_id == external_id)
        return session.scalars(query).one()


# ---- pure helpers ----


def test_to_local_applies_the_offset_and_drops_the_timezone() -> None:
    local = _to_local(datetime(2026, 5, 25, 21, 10, tzinfo=UTC), timedelta(hours=1))

    assert local == datetime(2026, 5, 25, 22, 10)
    assert local.tzinfo is None


# ---- list_activity_cards ----


def test_cards_are_listed_newest_first(engine: Engine) -> None:
    with Session(engine) as session:
        cards = list_activity_cards(session, date(2025, 1, 1), date(2026, 12, 31))

    assert [card.start_time_local.date() for card in cards] == [
        date(2026, 10, 14),
        date(2026, 5, 25),
        date(2025, 12, 31),
    ]


def test_period_bounds_are_both_included(engine: Engine) -> None:
    """from = to = the day of a run: that run is listed."""
    with Session(engine) as session:
        cards = list_activity_cards(session, date(2026, 5, 25), date(2026, 5, 25))

    assert [card.id for card in cards] == [id_of(engine, MOROCCO)]


def test_period_without_run_gives_an_empty_list(engine: Engine) -> None:
    with Session(engine) as session:
        assert list_activity_cards(session, date(2026, 6, 1), date(2026, 6, 30)) == []


def test_card_matches_garmin_connect(engine: Engine) -> None:
    """Morocco fixture: local time 22:10 (as shown by Garmin), duration = timer time."""
    with Session(engine) as session:
        (card,) = list_activity_cards(session, date(2026, 5, 25), date(2026, 5, 25))

    assert card.name is None
    assert card.start_time_local == datetime(2026, 5, 25, 22, 10, 27)
    assert card.distance_m == pytest.approx(4999.09, abs=0.01)
    assert card.duration_s == pytest.approx(1933.26, abs=0.01)
    assert card.avg_pace_s_per_km == pytest.approx(1933.26 / 4999.09 * 1000, abs=0.01)
    assert card.avg_hr == 174


def test_card_name_is_the_garmin_connect_name(engine: Engine) -> None:
    with Session(engine) as session:
        (card,) = list_activity_cards(session, date(2025, 12, 31), date(2025, 12, 31))

    assert card.name == "Rabat Course à pied"


# ---- get_activity_detail ----


def test_detail_has_every_lap_numbered_from_1(engine: Engine) -> None:
    with Session(engine) as session:
        detail = get_activity_detail(session, id_of(engine, PARIS))

    assert detail is not None
    assert detail.card.id == id_of(engine, PARIS)
    assert [lap.index for lap in detail.laps] == list(range(1, 18))


def test_lap_times_are_local_times_of_the_run(engine: Engine) -> None:
    """Laps are stored in UTC: they get the same offset as the run (UTC+1 in Morocco)."""
    with Session(engine) as session:
        detail = get_activity_detail(session, id_of(engine, MOROCCO))

    assert detail is not None
    first, last = detail.laps[0], detail.laps[-1]
    assert first.start_time_local == detail.card.start_time_local
    assert first.end_time_local == datetime(2026, 5, 25, 22, 17, 16)
    assert last.trigger == "session_end"
    assert all(lap.start_time_local.tzinfo is None for lap in detail.laps)


def test_lap_distances_add_up_to_the_run_distance(engine: Engine) -> None:
    with Session(engine) as session:
        detail = get_activity_detail(session, id_of(engine, RABAT))

    assert detail is not None
    total = sum(lap.distance_m for lap in detail.laps)
    assert total == pytest.approx(detail.card.distance_m, abs=1.0)


def test_running_totals_chain_from_one_lap_to_the_next(engine: Engine) -> None:
    """Paris fixture (17 laps): lap 1 starts at 0, lap n starts where lap n-1 ends."""
    with Session(engine) as session:
        detail = get_activity_detail(session, id_of(engine, PARIS))

    assert detail is not None
    first = detail.laps[0]
    assert (first.start_distance_m, first.start_duration_s) == (0.0, 0.0)
    for previous, lap in pairwise(detail.laps):
        assert lap.start_distance_m == previous.end_distance_m
        assert lap.start_duration_s == previous.end_duration_s


def test_running_totals_end_at_the_run_totals(engine: Engine) -> None:
    """The last lap ends at the sum of the laps, close to the run's distance and timer time."""
    with Session(engine) as session:
        detail = get_activity_detail(session, id_of(engine, PARIS))

    assert detail is not None
    last = detail.laps[-1]
    assert last.end_distance_m == pytest.approx(sum(lap.distance_m for lap in detail.laps))
    assert last.end_duration_s == pytest.approx(sum(lap.duration_s for lap in detail.laps))
    assert last.end_distance_m == pytest.approx(detail.card.distance_m, abs=1.0)
    assert last.end_duration_s == pytest.approx(detail.card.duration_s, abs=1.0)


def test_unknown_id_gives_none(engine: Engine) -> None:
    with Session(engine) as session:
        assert get_activity_detail(session, 999) is None


# ---- labels (F10) ----

WHOLE_PERIOD = (date(2025, 12, 1), date(2026, 12, 31))  # the 3 fixtures


def label(engine: Engine, external_id: str, codes: list[str]) -> None:
    with Session(engine) as session, session.begin():
        set_activity_labels(session, id_of(engine, external_id), codes)


def filtered_ids(engine: Engine, labels: list[str], unlabelled: bool) -> list[int]:
    with Session(engine) as session:
        cards = list_activity_cards(session, *WHOLE_PERIOD, labels=labels, unlabelled=unlabelled)
        return sorted(card.id for card in cards)


def test_detail_gives_the_labels_in_display_order(engine: Engine) -> None:
    label(engine, PARIS, ["treadmill", "easy"])

    with Session(engine) as session:
        detail = get_activity_detail(session, id_of(engine, PARIS))

    assert detail is not None
    assert detail.labels == ["easy", "treadmill"]


def test_detail_without_label_gives_an_empty_list(engine: Engine) -> None:
    with Session(engine) as session:
        detail = get_activity_detail(session, id_of(engine, PARIS))

    assert detail is not None
    assert detail.labels == []


def test_cards_are_filtered_by_label_with_or_logic(engine: Engine) -> None:
    label(engine, RABAT, ["easy"])
    label(engine, MOROCCO, ["race"])
    rabat, morocco, paris = (id_of(engine, run) for run in (RABAT, MOROCCO, PARIS))

    assert filtered_ids(engine, [], False) == sorted([rabat, morocco, paris])
    assert filtered_ids(engine, ["easy", "race"], False) == sorted([rabat, morocco])
    assert filtered_ids(engine, ["easy"], True) == sorted([rabat, paris])
    assert filtered_ids(engine, [], True) == [paris]


# ---- neighbour of a run (step 2: arrows of the Activity page) ----

PREVIOUS = NeighbourDirection.PREVIOUS
NEXT = NeighbourDirection.NEXT


@pytest.fixture
def empty_engine() -> Engine:
    """In-memory database built by the migrations, without any run."""
    engine = make_engine(Path(":memory:"))
    upgrade_schema(engine)
    return engine


def add_bare_run(engine: Engine, external_id: str, start: datetime) -> int:
    """A run without laps, only what the neighbour needs: its start. Returns its id.

    The external_id is chosen by the test, so two runs can share the same start.
    """
    run = ActivityRow(
        source="garmin",
        external_id=external_id,
        sha256=external_id,
        device_serial=None,
        time_created=start,
        sport="running",
        sub_sport=None,
        name=None,
        start_time_utc=start,
        start_time_local=start.replace(tzinfo=None),
        local_date=start.date(),
        iso_year=start.isocalendar().year,
        iso_week=start.isocalendar().week,
        year=start.year,
        month=start.month,
        distance_m=5000.0,
        timer_time_s=1800.0,
        elapsed_time_s=1800.0,
        avg_speed_mps=5000.0 / 1800.0,
        avg_hr=None,
        max_hr=None,
        watch_hr_max=None,
        elevation_gain_m=None,
        elevation_loss_m=None,
    )
    with Session(engine) as session, session.begin():
        session.add(run)
        session.flush()  # assigns the id
        return run.id


def neighbour(engine: Engine, activity_id: int, direction: NeighbourDirection) -> int | None:
    with Session(engine) as session:
        result = get_activity_neighbour(session, activity_id, direction)
    return None if result is None else result.id


@pytest.fixture
def three_runs(empty_engine: Engine) -> tuple[Engine, int, int, int]:
    """Three runs inserted out of time order (middle, newest, oldest): the ids do not
    follow the starts, so "id +- 1" would give wrong neighbours. Returns
    (engine, oldest, middle, newest)."""
    middle = add_bare_run(empty_engine, "middle", datetime(2026, 10, 8, 7, 0, tzinfo=UTC))
    newest = add_bare_run(empty_engine, "newest", datetime(2026, 10, 15, 7, 0, tzinfo=UTC))
    oldest = add_bare_run(empty_engine, "oldest", datetime(2026, 10, 1, 7, 0, tzinfo=UTC))
    return empty_engine, oldest, middle, newest


def test_first_run_has_no_previous_and_the_next_one_is_newer(
    three_runs: tuple[Engine, int, int, int],
) -> None:
    engine, oldest, middle, _newest = three_runs

    assert neighbour(engine, oldest, PREVIOUS) is None
    assert neighbour(engine, oldest, NEXT) == middle


def test_middle_run_has_both_neighbours_by_start_time(
    three_runs: tuple[Engine, int, int, int],
) -> None:
    engine, oldest, middle, newest = three_runs

    assert neighbour(engine, middle, PREVIOUS) == oldest
    assert neighbour(engine, middle, NEXT) == newest


def test_last_run_has_no_next_and_the_previous_one_is_older(
    three_runs: tuple[Engine, int, int, int],
) -> None:
    engine, _oldest, middle, newest = three_runs

    assert neighbour(engine, newest, PREVIOUS) == middle
    assert neighbour(engine, newest, NEXT) is None


def test_single_run_has_no_neighbour(empty_engine: Engine) -> None:
    only = add_bare_run(empty_engine, "only", datetime(2026, 10, 1, 7, 0, tzinfo=UTC))

    assert neighbour(empty_engine, only, PREVIOUS) is None
    assert neighbour(empty_engine, only, NEXT) is None


def test_identical_starts_are_ordered_by_id(empty_engine: Engine) -> None:
    start = datetime(2026, 10, 1, 7, 0, tzinfo=UTC)
    before = add_bare_run(empty_engine, "before", start - timedelta(days=1))
    first = add_bare_run(empty_engine, "first", start)
    second = add_bare_run(empty_engine, "second", start)
    after = add_bare_run(empty_engine, "after", start + timedelta(days=1))

    # Order: before, first, second, after; each run is reached once, none is skipped.
    assert neighbour(empty_engine, first, PREVIOUS) == before
    assert neighbour(empty_engine, first, NEXT) == second
    assert neighbour(empty_engine, second, PREVIOUS) == first
    assert neighbour(empty_engine, second, NEXT) == after


def test_neighbour_of_an_unknown_id_raises(empty_engine: Engine) -> None:
    with Session(empty_engine) as session, pytest.raises(ActivityNotFoundError):
        get_activity_neighbour(session, 999, NEXT)


def test_neighbour_is_returned_as_the_model(three_runs: tuple[Engine, int, int, int]) -> None:
    engine, oldest, middle, _newest = three_runs

    with Session(engine) as session:
        assert get_activity_neighbour(session, oldest, NEXT) == ActivityNeighbour(id=middle)
