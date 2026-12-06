"""Unit tests for the run labels service (F10, analytics/services/labels.py).

In-memory database built by the migrations, so the catalogue is the real one (15 labels).
Runs are inserted without laps: only their identity matters here.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from coach.analytics.models import ActivityLabels
from coach.analytics.services.labels import UnknownLabelError, list_labels, set_activity_labels
from coach.db import repositories
from coach.db.engine import make_engine, upgrade_schema
from coach.domain.models import LabelFamily, ParsedActivity


@pytest.fixture
def engine() -> Engine:
    engine = make_engine(Path(":memory:"))
    upgrade_schema(engine)
    return engine


def add_run(engine: Engine, external_id: str) -> int:
    """Store a run without laps; returns its id."""
    start = datetime(2026, 10, 14, 17, 0, tzinfo=UTC)
    activity = ParsedActivity(
        device_serial=None,
        time_created=start,
        sport="running",
        sub_sport="generic",
        start_time_utc=start,
        start_time_local=start.replace(tzinfo=None),
        distance_m=10000.0,
        timer_time_s=3000.0,
        elapsed_time_s=3000.0,
        avg_speed_mps=10000.0 / 3000.0,
        avg_hr=150,
        max_hr=170,
        watch_hr_max=None,
        laps=(),
        records=(),
        skipped_records=0,
    )
    with Session(engine) as session, session.begin():
        row = repositories.insert_activity(
            session, "garmin", external_id, external_id, None, activity
        )
        session.flush()  # assigns the id
        return row.id


def set_labels(engine: Engine, activity_id: int, codes: list[str]) -> ActivityLabels | None:
    with Session(engine) as session, session.begin():
        return set_activity_labels(session, activity_id, codes)


def stored_labels(engine: Engine, activity_id: int) -> list[str]:
    with Session(engine) as session:
        labels = repositories.labels_by_activity(session, [activity_id]).get(activity_id, [])
        return [label.code for label in labels]


def test_the_catalogue_has_the_15_labels_in_three_families(engine: Engine) -> None:
    with Session(engine) as session:
        labels = list_labels(session)

    assert len(labels) == 15
    assert labels[0].code == "easy"
    assert labels[0].family == LabelFamily.AEROBIC
    assert labels[0].display_order == 1
    families = [label.family for label in labels]
    assert families.count(LabelFamily.AEROBIC) == 3
    assert families.count(LabelFamily.NON_AEROBIC) == 7
    assert families.count(LabelFamily.CONTEXT) == 5


def test_set_labels_returns_them_in_display_order_each_once(engine: Engine) -> None:
    run_id = add_run(engine, "1")

    result = set_labels(engine, run_id, ["long", "easy", "easy"])

    assert result == ActivityLabels(labels=["easy", "long"])
    assert stored_labels(engine, run_id) == ["easy", "long"]


def test_set_labels_replaces_the_whole_set(engine: Engine) -> None:
    run_id = add_run(engine, "1")
    set_labels(engine, run_id, ["easy", "long"])

    set_labels(engine, run_id, ["long", "race"])  # easy removed, race added

    assert stored_labels(engine, run_id) == ["long", "race"]


def test_an_empty_list_removes_every_label(engine: Engine) -> None:
    run_id = add_run(engine, "1")
    set_labels(engine, run_id, ["easy"])

    result = set_labels(engine, run_id, [])

    assert result == ActivityLabels(labels=[])
    assert stored_labels(engine, run_id) == []


def test_the_labels_of_one_run_do_not_touch_another(engine: Engine) -> None:
    first = add_run(engine, "1")
    second = add_run(engine, "2")
    set_labels(engine, second, ["race"])

    set_labels(engine, first, ["easy"])

    assert stored_labels(engine, second) == ["race"]


def test_an_unknown_id_gives_none(engine: Engine) -> None:
    assert set_labels(engine, 999, ["easy"]) is None


def test_an_unknown_code_raises_and_changes_nothing(engine: Engine) -> None:
    run_id = add_run(engine, "1")
    set_labels(engine, run_id, ["easy"])

    with pytest.raises(UnknownLabelError) as error:
        set_labels(engine, run_id, ["long", "nope", "bad"])

    assert error.value.codes == ["bad", "nope"]
    assert stored_labels(engine, run_id) == ["easy"]
