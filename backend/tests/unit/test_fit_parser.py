"""Unit tests for the FIT parser.

Two kinds of tests:
- real FIT files (tests/fixtures/), compared with the values computed by Garmin Connect;
- fake decoded messages given to `_build_activity`, for the cases no real file covers
  (not a run, multisport, missing local time...). This is why decoding and mapping are
  two separate functions in fit_parser.py.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from coach.parsing.errors import FitParseError, NotRunningError
from coach.parsing.fit_parser import FIT_EPOCH, _build_activity, parse_fit

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"

# Reference values from Garmin Connect (summary JSON saved by `coach sync`, computed by
# Garmin's servers independently of our parser): distance (m), duration (s), average HR,
# lap count, local start time.
GARMIN_CONNECT_VALUES = {
    "21405677361": (8027.89, 2650.31, 192, 9, datetime(2025, 12, 31, 18, 59, 40)),  # Rabat, UTC+1
    "23012624490": (4999.09, 1933.26, 174, 5, datetime(2026, 5, 25, 22, 10, 27)),  # Morocco, UTC+1
    "24725700236": (16004.48, 6536.12, 157, 17, datetime(2026, 10, 14, 18, 59, 31)),  # Paris
}

# Elevation gain and loss (m) of the whole run, from the FIT `session` message. Garmin
# Connect cannot be the reference here: its JSON values are corrected on Garmin's servers
# (elevationCorrected). Only the fixtures where every lap has an elevation are listed.
SESSION_ELEVATION = {
    "23012624490": (94, 122),
    "24725700236": (862, 856),
}


def read_fixture(activity_id: str) -> bytes:
    return (FIXTURES_DIR / f"{activity_id}.fit").read_bytes()


# ---- real FIT files ----


@pytest.mark.parametrize("activity_id", GARMIN_CONNECT_VALUES)
def test_fixture_matches_garmin_connect(activity_id: str) -> None:
    """Spec acceptance criterion: same values as Garmin Connect (run once per fixture)."""
    distance_m, duration_s, avg_hr, lap_count, start_local = GARMIN_CONNECT_VALUES[activity_id]

    activity = parse_fit(read_fixture(activity_id))

    assert activity.distance_m == pytest.approx(distance_m, abs=0.01)
    assert activity.timer_time_s == pytest.approx(duration_s, abs=0.01)
    assert activity.avg_hr == avg_hr
    assert len(activity.laps) == lap_count
    assert activity.start_time_local == start_local


@pytest.mark.parametrize("activity_id", GARMIN_CONNECT_VALUES)
def test_fixture_respects_domain_conventions(activity_id: str) -> None:
    """Instants in aware UTC, local time naive, laps numbered from 1 in time order."""
    activity = parse_fit(read_fixture(activity_id))

    assert activity.sport == "running"
    assert activity.start_time_utc.utcoffset() == timedelta(0)
    assert activity.time_created.utcoffset() == timedelta(0)
    assert activity.start_time_local.tzinfo is None
    assert [lap.index for lap in activity.laps] == list(range(1, len(activity.laps) + 1))
    lap_starts = [lap.start_time_utc for lap in activity.laps]
    assert lap_starts == sorted(lap_starts)
    assert all(lap.start_time_utc.utcoffset() == timedelta(0) for lap in activity.laps)


@pytest.mark.parametrize("activity_id", SESSION_ELEVATION)
def test_lap_elevations_add_up_to_the_session_total(activity_id: str) -> None:
    """Each lap's elevation is read: their sum matches the watch total for the run.

    1 m of tolerance: the watch rounds each lap and the total separately (observed: 855 vs 856).
    """
    ascent_m, descent_m = SESSION_ELEVATION[activity_id]

    laps = parse_fit(read_fixture(activity_id)).laps

    assert sum(lap.ascent_m for lap in laps) == pytest.approx(ascent_m, abs=1)
    assert sum(lap.descent_m for lap in laps) == pytest.approx(descent_m, abs=1)


def test_laps_without_elevation_in_the_file_give_none_not_zero() -> None:
    """Fixture 21405677361: the first 7 laps have no elevation, the last 2 have one."""
    laps = parse_fit(read_fixture("21405677361")).laps

    assert [lap.ascent_m for lap in laps[:7]] == [None] * 7
    assert [lap.descent_m for lap in laps[:7]] == [None] * 7
    assert all(lap.ascent_m is not None for lap in laps[7:])


@pytest.mark.parametrize("activity_id", GARMIN_CONNECT_VALUES)
def test_fixture_has_the_watch_hr_max(activity_id: str) -> None:
    """Presence only: the exact value is checked on fake messages (no health data here)."""
    assert isinstance(parse_fit(read_fixture(activity_id)).watch_hr_max, int)


def test_run_on_december_31_belongs_to_week_1_of_next_iso_year() -> None:
    activity = parse_fit(read_fixture("21405677361"))  # 31/12/2025, 18:59 local

    assert (activity.iso_year, activity.iso_week) == (2026, 1)


def test_bytes_that_are_not_a_fit_raise_fit_parse_error() -> None:
    with pytest.raises(FitParseError):
        parse_fit(b"this is not a FIT file")


def test_empty_bytes_raise_fit_parse_error() -> None:
    with pytest.raises(FitParseError):
        parse_fit(b"")


# ---- fake decoded messages ----

START = datetime(2026, 10, 14, 17, 0, tzinfo=UTC)
END = START + timedelta(minutes=30)


def fit_seconds(instant: datetime) -> int:
    """Seconds since FIT_EPOCH: the integer format of `activity.local_timestamp`."""
    return int((instant - FIT_EPOCH).total_seconds())


def fake_lap(start: datetime, **overrides: Any) -> dict[str, Any]:
    lap = {
        "start_time": start,
        "timestamp": start + timedelta(minutes=5),
        "total_distance": 1000.0,
        "total_timer_time": 300.0,
        "total_elapsed_time": 300.0,
        "enhanced_avg_speed": 3.33,
        "avg_heart_rate": 150,
        "max_heart_rate": 160,
        "lap_trigger": "distance",
        "total_ascent": 12,
        "total_descent": 8,
    }
    return {**lap, **overrides}


def fake_messages(**session_overrides: Any) -> dict[str, list[dict[str, Any]]]:
    """Minimal valid decoded FIT run, in Paris summer time (UTC+2)."""
    session = {
        "sport": "running",
        "sub_sport": "generic",
        "start_time": START,
        "total_distance": 6000.0,
        "total_timer_time": 1800.0,
        "total_elapsed_time": 1850.0,
        "enhanced_avg_speed": 3.33,
        "avg_speed": 3.3,
        "avg_heart_rate": 150,
        "max_heart_rate": 170,
    }
    return {
        "file_id_mesgs": [{"serial_number": 123456, "time_created": START}],
        "activity_mesgs": [
            {"timestamp": END, "local_timestamp": fit_seconds(END) + 2 * 3600},
        ],
        "session_mesgs": [{**session, **session_overrides}],
        "lap_mesgs": [fake_lap(START)],
        # One per lap and one for the session, like a real file; HR max 1 is a decoy.
        "time_in_zone_mesgs": [
            {"reference_mesg": "lap", "reference_index": 0, "max_heart_rate": 1},
            {"reference_mesg": "session", "reference_index": 0, "max_heart_rate": 190},
        ],
    }


def test_fake_messages_build_a_valid_activity() -> None:
    """Sanity check of the helper itself, and of the local time computation (UTC+2)."""
    activity = _build_activity(fake_messages())

    assert activity.start_time_local == datetime(2026, 10, 14, 19, 0)
    assert activity.device_serial == 123456


def test_not_a_run_raises_not_running_error() -> None:
    with pytest.raises(NotRunningError):
        _build_activity(fake_messages(sport="cycling"))


def test_several_sessions_raise_fit_parse_error() -> None:
    """Multisport file (e.g. triathlon): rejected in V1."""
    messages = fake_messages()
    messages["session_mesgs"].append(dict(messages["session_mesgs"][0]))

    with pytest.raises(FitParseError):
        _build_activity(messages)


def test_missing_local_timestamp_raises_fit_parse_error() -> None:
    """No timezone fallback in V1: the file is rejected rather than given a wrong local time."""
    messages = fake_messages()
    del messages["activity_mesgs"][0]["local_timestamp"]

    with pytest.raises(FitParseError, match="local_timestamp"):
        _build_activity(messages)


def test_missing_activity_message_raises_fit_parse_error() -> None:
    messages = fake_messages()
    messages["activity_mesgs"] = []

    with pytest.raises(FitParseError, match="activity_mesgs"):
        _build_activity(messages)


def test_missing_required_session_field_raises_fit_parse_error() -> None:
    messages = fake_messages()
    del messages["session_mesgs"][0]["total_distance"]

    with pytest.raises(FitParseError, match="total_distance"):
        _build_activity(messages)


def test_enhanced_avg_speed_is_preferred_over_avg_speed() -> None:
    activity = _build_activity(fake_messages(enhanced_avg_speed=3.33, avg_speed=3.3))

    assert activity.avg_speed_mps == 3.33


def test_avg_speed_is_used_when_enhanced_is_missing() -> None:
    activity = _build_activity(fake_messages(enhanced_avg_speed=None, avg_speed=3.3))

    assert activity.avg_speed_mps == 3.3


def test_missing_heart_rate_gives_none_not_an_error() -> None:
    """A run without HR sensor is valid: HR fields are None and has_hr is False."""
    activity = _build_activity(fake_messages(avg_heart_rate=None, max_heart_rate=None))

    assert activity.avg_hr is None
    assert not activity.has_hr


def test_laps_are_sorted_by_start_time_and_numbered_from_1() -> None:
    messages = fake_messages()
    second = START + timedelta(minutes=5)
    messages["lap_mesgs"] = [fake_lap(second, lap_trigger="manual"), fake_lap(START)]

    activity = _build_activity(messages)

    assert [lap.index for lap in activity.laps] == [1, 2]
    assert [lap.start_time_utc for lap in activity.laps] == [START, second]
    assert activity.laps[1].trigger == "manual"


def test_lap_elevation_is_converted_to_float() -> None:
    """Stored as integer metres in the FIT file; float in the domain."""
    lap = _build_activity(fake_messages()).laps[0]

    assert (lap.ascent_m, lap.descent_m) == (12.0, 8.0)
    assert isinstance(lap.ascent_m, float)


def test_missing_lap_elevation_gives_none() -> None:
    """An invalid field is absent from the decoded message: None, and not an error."""
    messages = fake_messages()
    messages["lap_mesgs"] = [fake_lap(START, total_ascent=None, total_descent=None)]

    lap = _build_activity(messages).laps[0]

    assert lap.ascent_m is None
    assert lap.descent_m is None


def test_watch_hr_max_comes_from_the_session_time_in_zone() -> None:
    """The lap time_in_zone messages are ignored, even when listed first."""
    assert _build_activity(fake_messages()).watch_hr_max == 190


def test_no_session_time_in_zone_gives_no_watch_hr_max() -> None:
    messages = fake_messages()
    messages["time_in_zone_mesgs"] = messages["time_in_zone_mesgs"][:1]  # lap message only

    assert _build_activity(messages).watch_hr_max is None
