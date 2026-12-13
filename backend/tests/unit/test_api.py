"""Unit tests for the HTTP API (api/main.py), through FastAPI's TestClient (no real server).

The database is a file in tmp_path, not `:memory:`: FastAPI runs the routes in another
thread, and an in-memory SQLite database would look empty from there.
The computations themselves are tested in test_activities.py, test_analysis.py and
test_progress.py: here,
only HTTP matters (routes, parameters, status codes, JSON shape).
"""

import json
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coach.aero.client import FakeChatClient
from coach.analytics.science.ef.ef import DecouplingVerdict, Flag, Reason, Reliability
from coach.api.main import create_app
from coach.db.engine import make_engine, upgrade_schema
from coach.ingestion.process import process
from coach.storage.raw_store import RawStore
from stored_runs import FROM, TO, add_run

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"
FIXTURE_IDS = ("21405677361", "23012624490", "24725700236")


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    """API on a database filled with the 3 fixtures, built like `coach serve` does."""
    fit_dir = tmp_path / "raw" / "garmin" / "fit"
    fit_dir.mkdir(parents=True)
    for activity_id in FIXTURE_IDS:
        (fit_dir / f"{activity_id}.fit").write_bytes(
            (FIXTURES_DIR / f"{activity_id}.fit").read_bytes()
        )
    engine = make_engine(tmp_path / "coach.db")
    upgrade_schema(engine)
    process(RawStore(tmp_path / "raw"), engine)
    return TestClient(create_app(engine))


def test_list_returns_the_cards_of_the_period_newest_first(client: TestClient) -> None:
    response = client.get("/api/activities", params={"from": "2026-01-01", "to": "2026-12-31"})

    assert response.status_code == 200
    cards = response.json()
    assert [card["start_time_local"] for card in cards] == [
        "2026-10-14T18:59:31",
        "2026-05-25T22:10:27",
    ]
    assert set(cards[0]) == {
        "id",
        "name",
        "start_time_local",
        "distance_m",
        "duration_s",
        "avg_pace_s_per_km",
        "avg_hr",
    }


def test_list_of_a_period_without_run_is_empty(client: TestClient) -> None:
    response = client.get("/api/activities", params={"from": "2026-06-01", "to": "2026-06-30"})

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    "params",
    [
        {},  # both dates are required
        {"from": "2026-01-01"},
        {"from": "01/01/2026", "to": "2026-12-31"},  # not YYYY-MM-DD
        {"from": "2026-12-31", "to": "2026-01-01"},  # from after to
    ],
)
def test_list_with_invalid_dates_gives_422(client: TestClient, params: dict[str, str]) -> None:
    assert client.get("/api/activities", params=params).status_code == 422


def test_detail_returns_the_card_and_its_laps(client: TestClient) -> None:
    (card,) = client.get(
        "/api/activities", params={"from": "2026-05-25", "to": "2026-05-25"}
    ).json()

    response = client.get(f"/api/activities/{card['id']}")

    assert response.status_code == 200
    detail = response.json()
    assert detail["card"] == card
    assert len(detail["laps"]) == 5
    assert detail["laps"][0]["start_time_local"] == "2026-05-25T22:10:27"
    assert set(detail["laps"][0]) == {
        "index",
        "start_time_local",
        "end_time_local",
        "distance_m",
        "duration_s",
        "avg_pace_s_per_km",
        "avg_hr",
        "max_hr",
        "trigger",
        "start_distance_m",
        "end_distance_m",
        "start_duration_s",
        "end_duration_s",
    }
    assert detail["laps"][0]["start_distance_m"] == 0.0


def test_detail_of_an_unknown_id_gives_404(client: TestClient) -> None:
    response = client.get("/api/activities/999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Activity not found"}


def test_detail_with_a_non_integer_id_gives_422(client: TestClient) -> None:
    assert client.get("/api/activities/abc").status_code == 422


def test_neighbour_returns_the_id_of_the_older_run(client: TestClient) -> None:
    # The 3 fixtures: 31/12/2025, 25/05/2026, 14/10/2026.
    middle = card_id(client, "2026-05-25")
    oldest = card_id(client, "2025-12-31")

    response = client.get(f"/api/activities/{middle}/neighbour", params={"direction": "previous"})

    assert response.status_code == 200
    assert response.json() == {"id": oldest}


def test_neighbour_at_an_end_gives_200_and_null(client: TestClient) -> None:
    newest = card_id(client, "2026-10-14")

    response = client.get(f"/api/activities/{newest}/neighbour", params={"direction": "next"})

    assert response.status_code == 200
    assert response.json() is None


def test_neighbour_of_an_unknown_id_gives_404(client: TestClient) -> None:
    response = client.get("/api/activities/999/neighbour", params={"direction": "next"})

    assert response.status_code == 404
    assert response.json() == {"detail": "Activity not found"}


@pytest.mark.parametrize("params", [{"direction": "sideways"}, {}])
def test_neighbour_with_an_invalid_direction_gives_422(
    client: TestClient, params: dict[str, str]
) -> None:
    some_run = card_id(client, "2026-05-25")

    assert client.get(f"/api/activities/{some_run}/neighbour", params=params).status_code == 422


# ---- /api/weeks ----


def test_weeks_without_dates_returns_the_last_12_weeks(client: TestClient) -> None:
    response = client.get("/api/weeks")

    assert response.status_code == 200
    weeks = response.json()["weeks"]
    assert len(weeks) == 12
    assert weeks[0]["is_complete"] is False  # the current week comes first


def test_weeks_with_only_to_returns_the_12_weeks_ending_with_it(client: TestClient) -> None:
    weeks = client.get("/api/weeks", params={"to": "2026-05-31"}).json()["weeks"]

    assert len(weeks) == 12
    assert weeks[0]["week_start"] == "2026-05-25"
    assert weeks[0]["run_count"] == 1


def test_weeks_response_has_the_spec_shape(client: TestClient) -> None:
    response = client.get("/api/weeks", params={"from": "2026-10-14", "to": "2026-10-14"})

    assert response.status_code == 200
    (week,) = response.json()["weeks"]
    assert set(week) == {
        "iso_year",
        "iso_week",
        "week_start",
        "distance_m",
        "duration_s",
        "run_count",
        "is_complete",
        "activities",
    }
    assert (week["iso_week"], week["week_start"], week["run_count"]) == (42, "2026-10-12", 1)
    assert week["activities"][0]["start_time_local"] == "2026-10-14T18:59:31"


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2026-12-31", "to": "2026-01-01"},  # from after to
        {"from": "31/12/2026"},  # not YYYY-MM-DD
    ],
)
def test_weeks_with_invalid_dates_gives_422(client: TestClient, params: dict[str, str]) -> None:
    assert client.get("/api/weeks", params=params).status_code == 422


# ---- F9: /api/activities/{id}/analysis and /api/analysis/ef ----

REASONS = {reason.value for reason in Reason}
FLAGS = {flag.value for flag in Flag}
RELIABILITIES = {level.value for level in Reliability}
VERDICTS = {verdict.value for verdict in DecouplingVerdict}
EASY_RUN_DAY = "2026-10-14"


def label_easy_run(client: TestClient) -> int:
    """Label the run of 14/10 easy, and return its id.

    Once the warm-up is removed (science.md §4), its laps below the aerobic ceiling last
    11 min only: it needs an aerobic label to be analysable.
    """
    (card,) = client.get(
        "/api/activities", params={"from": EASY_RUN_DAY, "to": EASY_RUN_DAY}
    ).json()
    client.put(f"/api/activities/{card['id']}/labels", json={"labels": ["easy"]})
    return card["id"]


def test_analysis_returns_codes_only(client: TestClient) -> None:
    activity_id = label_easy_run(client)

    response = client.get(f"/api/activities/{activity_id}/analysis")

    assert response.status_code == 200
    analysis = response.json()
    assert set(analysis) == {
        "activity_id",
        "algorithm_version",
        "analysable",
        "reasons",
        "portion",
        "ef",
        "decoupling_pct",
        "decoupling_verdict",
        "flags",
        "reliability",
    }
    assert analysis["activity_id"] == activity_id
    assert analysis["algorithm_version"] == "ef-1"
    # Codes from closed lists, never sentences.
    assert set(analysis["reasons"]) <= REASONS
    assert set(analysis["flags"]) <= FLAGS
    # This fixture is analysable: every field is filled, the portion included.
    assert analysis["analysable"] is True
    assert analysis["reliability"] in RELIABILITIES
    assert analysis["decoupling_verdict"] in VERDICTS
    assert set(analysis["portion"]) == {
        "first_lap",
        "last_lap",
        "lap_count",
        "start_time_local",
        "end_time_local",
        "duration_s",
        "distance_m",
        "first_lap_fraction",
    }


def test_analysis_of_an_unknown_id_gives_404(client: TestClient) -> None:
    response = client.get("/api/activities/999/analysis")

    assert response.status_code == 404
    assert response.json() == {"detail": "Activity not found"}


def test_analysis_with_a_non_integer_id_gives_422(client: TestClient) -> None:
    assert client.get("/api/activities/abc/analysis").status_code == 422


def test_ef_series_has_the_spec_shape(client: TestClient) -> None:
    label_easy_run(client)

    response = client.get("/api/analysis/ef", params={"from": "2025-01-01", "to": "2026-12-31"})

    assert response.status_code == 200
    ef_series = response.json()
    assert set(ef_series) == {
        "algorithm_version",
        "points",
        "run_count",
        "eligible_count",
        "trend_line",
        "change_pct",
        "min_runs_for_trend",
        "min_trend_span_days",
        "has_trend",
    }
    assert ef_series["run_count"] == 3
    assert ef_series["eligible_count"] == len(ef_series["points"]) == 1  # only 14/10 is eligible
    # 3 fixtures: fewer than 5 eligible runs, no trend.
    assert ef_series["has_trend"] is False
    assert ef_series["trend_line"] is None
    assert ef_series["change_pct"] is None
    for point in ef_series["points"]:
        assert set(point) == {
            "activity_id",
            "local_date",
            "name",
            "ef",
            "decoupling_pct",
            "avg_pace_s_per_km",
            "avg_hr",
            "portion_distance_m",
            "portion_duration_s",
            "reliability",
            "trend_ef",
        }
        assert point["reliability"] in RELIABILITIES
        assert point["trend_ef"] is None  # a single eligible run: fewer than 3 in the window


@pytest.mark.parametrize(
    "params",
    [
        {},  # both dates are required
        {"from": "2026-01-01"},
        {"from": "01/01/2026", "to": "2026-12-31"},  # not YYYY-MM-DD
        {"from": "2026-12-31", "to": "2026-01-01"},  # from after to
    ],
)
def test_ef_series_with_invalid_dates_gives_422(client: TestClient, params: dict[str, str]) -> None:
    assert client.get("/api/analysis/ef", params=params).status_code == 422


# --- Labels (F10) ---------------------------------------------------------------------------

WHOLE_PERIOD = {"from": "2025-12-01", "to": "2026-12-31"}  # the 3 fixtures


def card_id(client: TestClient, day: str) -> int:
    (card,) = client.get("/api/activities", params={"from": day, "to": day}).json()
    return card["id"]


def test_labels_returns_the_catalogue(client: TestClient) -> None:
    response = client.get("/api/labels")

    assert response.status_code == 200
    labels = response.json()
    assert len(labels) == 15
    assert labels[0] == {"code": "easy", "family": "aerobic", "display_order": 1}


def test_put_labels_replaces_the_set_and_the_detail_shows_it(client: TestClient) -> None:
    activity_id = card_id(client, "2026-05-25")
    assert client.get(f"/api/activities/{activity_id}").json()["labels"] == []

    first = client.put(f"/api/activities/{activity_id}/labels", json={"labels": ["long", "easy"]})
    second = client.put(f"/api/activities/{activity_id}/labels", json={"labels": ["race"]})

    assert first.status_code == 200
    assert first.json() == {"labels": ["easy", "long"]}
    assert second.json() == {"labels": ["race"]}
    assert client.get(f"/api/activities/{activity_id}").json()["labels"] == ["race"]


def test_put_labels_of_an_unknown_id_gives_404(client: TestClient) -> None:
    response = client.put("/api/activities/999999/labels", json={"labels": ["easy"]})

    assert response.status_code == 404


def test_put_an_unknown_label_gives_422_and_changes_nothing(client: TestClient) -> None:
    activity_id = card_id(client, "2026-05-25")
    client.put(f"/api/activities/{activity_id}/labels", json={"labels": ["easy"]})

    response = client.put(f"/api/activities/{activity_id}/labels", json={"labels": ["nope"]})

    assert response.status_code == 422
    assert client.get(f"/api/activities/{activity_id}").json()["labels"] == ["easy"]


def test_put_without_a_labels_list_gives_422(client: TestClient) -> None:
    activity_id = card_id(client, "2026-05-25")

    response = client.put(f"/api/activities/{activity_id}/labels", json={"label": "easy"})

    assert response.status_code == 422


def test_activities_are_filtered_by_repeated_labels_or_unlabelled(client: TestClient) -> None:
    morocco = card_id(client, "2026-05-25")
    paris = card_id(client, "2026-10-14")
    client.put(f"/api/activities/{morocco}/labels", json={"labels": ["easy"]})
    client.put(f"/api/activities/{paris}/labels", json={"labels": ["race"]})

    def ids(**filters: object) -> list[int]:
        cards = client.get("/api/activities", params={**WHOLE_PERIOD, **filters}).json()
        return sorted(card["id"] for card in cards)

    assert len(ids()) == 3
    assert ids(labels="easy") == [morocco]
    assert ids(labels=["easy", "race"]) == sorted([morocco, paris])  # ?labels=easy&labels=race
    assert len(ids(unlabelled="true")) == 1  # the Rabat run
    assert len(ids(labels="easy", unlabelled="true")) == 2


def test_weeks_totals_only_count_the_filtered_runs(client: TestClient) -> None:
    paris = card_id(client, "2026-10-14")
    client.put(f"/api/activities/{paris}/labels", json={"labels": ["easy"]})
    week = {"from": "2026-10-14", "to": "2026-10-14"}

    (with_easy,) = client.get("/api/weeks", params={**week, "labels": "easy"}).json()["weeks"]
    (with_race,) = client.get("/api/weeks", params={**week, "labels": "race"}).json()["weeks"]

    assert with_easy["run_count"] == 1
    assert with_easy["distance_m"] > 0
    assert (with_race["run_count"], with_race["distance_m"], with_race["activities"]) == (0, 0, [])


def test_ef_series_is_filtered_by_repeated_labels_or_unlabelled(client: TestClient) -> None:
    morocco = card_id(client, "2026-05-25")
    paris = card_id(client, "2026-10-14")
    client.put(f"/api/activities/{morocco}/labels", json={"labels": ["easy"]})
    client.put(f"/api/activities/{paris}/labels", json={"labels": ["long"]})

    def run_count(**filters: object) -> int:
        response = client.get("/api/analysis/ef", params={**WHOLE_PERIOD, **filters})
        assert response.status_code == 200
        return response.json()["run_count"]

    assert run_count() == 3
    assert run_count(labels="easy") == 1
    assert run_count(labels=["easy", "long"]) == 2  # ?labels=easy&labels=long
    assert run_count(unlabelled="true") == 1  # the Rabat run
    assert run_count(labels="easy", unlabelled="true") == 2


# ---- Step 3b: /api/analysis/speed-by-hr-band ----


def test_speed_by_hr_band_has_the_spec_shape(client: TestClient) -> None:
    response = client.get("/api/analysis/speed-by-hr-band", params=WHOLE_PERIOD)

    assert response.status_code == 200
    result = response.json()
    assert set(result) == {
        "status",
        "algorithm_version",
        "hr_max_bpm",
        "hr_max_source",
        "period_from",
        "period_to",
        "runs_count",
        "period_runs_count",
        "min_runs_per_band",
        "bands",
    }
    assert result["status"] == "ok"
    assert result["algorithm_version"] == "speed-by-hr-band-1"
    assert result["period_runs_count"] == 3
    assert result["min_runs_per_band"] == 6
    assert result["hr_max_source"] == "watch"  # no HR max entered: the one of the watch
    assert (result["period_from"], result["period_to"]) == (
        WHOLE_PERIOD["from"],
        WHOLE_PERIOD["to"],
    )
    assert result["runs_count"] == 3
    assert result["bands"]
    bands = result["bands"]
    # By increasing HR, without a gap: each band starts where the previous one ends.
    assert [b["band_end_pct"] for b in bands[:-1]] == [b["band_start_pct"] for b in bands[1:]]
    for band in result["bands"]:
        assert set(band) == {
            "band_start_pct",
            "band_end_pct",
            "band_start_bpm",
            "band_end_bpm",
            "status",
            "runs_count",
            "duration_s",
            "mean_pace_s_per_km",
            "slow_quartile_pace_s_per_km",
            "fast_quartile_pace_s_per_km",
            "segments",
        }
        # 3 fixtures: under the 6 runs of a band, counts and segments but no pace.
        assert band["status"] == "not_enough_runs"
        assert band["mean_pace_s_per_km"] is None
        # A band in between without segment is listed with 0 runs (filled gap).
        assert bool(band["segments"]) == (band["runs_count"] > 0)
        # Bounds in bpm (computed in test_speed_by_hr_band_bands.py): None for an open end.
        assert (band["band_start_bpm"] is None) == (band["band_start_pct"] is None)
        assert (band["band_end_bpm"] is None) == (band["band_end_pct"] is None)
        for segment in band["segments"]:
            assert set(segment) == {
                "activity_id",
                "local_date",
                "hr_pct",
                "distance_m",
                "duration_s",
                "pace_s_per_km",
            }


@pytest.mark.parametrize(
    "params",
    [
        {},  # both dates are required
        {"from": "2026-01-01"},
        {"from": "01/01/2026", "to": "2026-12-31"},  # not YYYY-MM-DD
        {"from": "2026-12-31", "to": "2026-01-01"},  # from after to
    ],
)
def test_speed_by_hr_band_with_invalid_dates_gives_422(
    client: TestClient, params: dict[str, str]
) -> None:
    assert client.get("/api/analysis/speed-by-hr-band", params=params).status_code == 422


def test_speed_by_hr_band_is_filtered_by_repeated_labels_or_unlabelled(client: TestClient) -> None:
    morocco = card_id(client, "2026-05-25")
    paris = card_id(client, "2026-10-14")
    client.put(f"/api/activities/{morocco}/labels", json={"labels": ["easy"]})
    client.put(f"/api/activities/{paris}/labels", json={"labels": ["long"]})

    def runs_count(**filters: object) -> int:
        response = client.get("/api/analysis/speed-by-hr-band", params={**WHOLE_PERIOD, **filters})
        assert response.status_code == 200
        return response.json()["runs_count"]

    # Each fixture has at least one segment, so runs_count counts the runs let through.
    assert runs_count() == 3
    assert runs_count(labels="easy") == 1
    assert runs_count(labels=["easy", "long"]) == 2  # ?labels=easy&labels=long
    assert runs_count(unlabelled="true") == 1  # the Rabat run
    assert runs_count(labels="easy", unlabelled="true") == 2


# ---- Aero: /api/aero/progress-ef ----

AERO_PERIOD = {"from": FROM.isoformat(), "to": TO.isoformat()}


def test_aero_is_disabled_without_a_model_client(client: TestClient) -> None:
    response = client.get("/api/aero/progress-ef", params=WHOLE_PERIOD)

    assert response.status_code == 200
    assert response.json() == {
        "status": "disabled",
        "headline": None,
        "answer": None,
        "cached": False,
    }


def test_aero_text_is_returned_then_cached(tmp_path: Path) -> None:
    # 5 hand-built runs over 16 days (enough for a trend), in a file: see the docstring.
    engine = make_engine(tmp_path / "coach.db")
    upgrade_schema(engine)
    run_ids = [add_run(engine, FROM + timedelta(days=offset)) for offset in [0, 4, 8, 12, 16]]
    text = {"headline": "Your efficiency is steady.", "answer": f"See [run:{run_ids[0]}]."}
    fake = FakeChatClient([json.dumps(text)])
    aero = TestClient(create_app(engine, fake))

    first = aero.get("/api/aero/progress-ef", params=AERO_PERIOD)
    second = aero.get("/api/aero/progress-ef", params=AERO_PERIOD)

    assert first.status_code == 200
    assert first.json() == {"status": "ok", **text, "cached": False}
    assert second.json() == {"status": "ok", **text, "cached": True}  # committed by the route
    assert len(fake.calls) == 1


def test_aero_without_enough_runs_needs_no_model(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "coach.db")
    upgrade_schema(engine)
    fake = FakeChatClient([])

    response = TestClient(create_app(engine, fake)).get("/api/aero/progress-ef", params=AERO_PERIOD)

    assert response.json()["status"] == "not_enough_data"
    assert fake.calls == []


def test_aero_with_from_after_to_gives_422(client: TestClient) -> None:
    params = {"from": "2026-12-31", "to": "2026-01-01"}

    assert client.get("/api/aero/progress-ef", params=params).status_code == 422


# ---- Aero: /api/aero/activity/{id} ----


def test_aero_activity_is_disabled_without_a_model_client(client: TestClient) -> None:
    run_id = card_id(client, "2026-05-25")

    response = client.get(f"/api/aero/activity/{run_id}")

    assert response.status_code == 200
    assert response.json() == {
        "status": "disabled",
        "headline": None,
        "answer": None,
        "cached": False,
    }


def test_aero_activity_text_is_returned_then_cached(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "coach.db")
    upgrade_schema(engine)
    run_id = add_run(engine, FROM)
    text = {"headline": "A steady run.", "answer": f"Your run [run:{run_id}] held its pace."}
    fake = FakeChatClient([json.dumps(text)])
    aero = TestClient(create_app(engine, fake))

    first = aero.get(f"/api/aero/activity/{run_id}")
    second = aero.get(f"/api/aero/activity/{run_id}")

    assert first.status_code == 200
    assert first.json() == {"status": "ok", **text, "cached": False}
    assert second.json() == {"status": "ok", **text, "cached": True}  # committed by the route
    assert len(fake.calls) == 1


def test_aero_activity_of_an_unknown_id_gives_404(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "coach.db")
    upgrade_schema(engine)
    fake = FakeChatClient([])

    response = TestClient(create_app(engine, fake)).get("/api/aero/activity/99999")

    assert response.status_code == 404
    assert fake.calls == []
