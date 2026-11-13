"""Unit tests for the activity card and per-lap detail (F4, analytics/activities.py).

Two kinds of tests:
- the pure helpers (title, pace, local time), without database;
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

from coach.analytics.activities import (
    _pace,
    _to_local,
    display_title,
    get_activity_detail,
    list_activity_cards,
)
from coach.analytics.labels import set_activity_labels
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


def test_title_is_the_garmin_name_when_present() -> None:
    assert display_title("Sortie longue", date(2026, 5, 25)) == "Sortie longue"


@pytest.mark.parametrize("name", [None, ""])
def test_title_defaults_to_the_local_date(name: str | None) -> None:
    assert display_title(name, date(2026, 5, 25)) == "Course du 25/05/2026"


def test_pace_is_duration_over_distance_in_seconds_per_km() -> None:
    assert _pace(duration_s=1650.0, distance_m=5000.0) == 330.0  # 5:30 /km


def test_pace_is_none_without_distance() -> None:
    assert _pace(duration_s=300.0, distance_m=0.0) is None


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

    assert card.title == "Course du 25/05/2026"
    assert card.start_time_local == datetime(2026, 5, 25, 22, 10, 27)
    assert card.distance_m == pytest.approx(4999.09, abs=0.01)
    assert card.duration_s == pytest.approx(1933.26, abs=0.01)
    assert card.avg_pace_s_per_km == pytest.approx(1933.26 / 4999.09 * 1000, abs=0.01)
    assert card.avg_hr == 174


def test_card_title_uses_the_garmin_connect_name(engine: Engine) -> None:
    with Session(engine) as session:
        (card,) = list_activity_cards(session, date(2025, 12, 31), date(2025, 12, 31))

    assert card.title == "Rabat Course à pied"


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
