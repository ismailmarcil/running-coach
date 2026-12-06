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

from coach.domain.models import Record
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


# Number of record messages in each file and of timer starts (counted with the FIT SDK).
RECORD_COUNTS = {"21405677361": 413, "23012624490": 376, "24725700236": 1756}
TIMER_STARTS = {"21405677361": 2, "23012624490": 1, "24725700236": 7}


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


@pytest.mark.parametrize("activity_id", GARMIN_CONNECT_VALUES)
def test_fixture_has_the_watch_hr_max(activity_id: str) -> None:
    """Presence only: the exact value is checked on fake messages (no health data here)."""
    assert isinstance(parse_fit(read_fixture(activity_id)).watch_hr_max, int)


def test_run_on_december_31_belongs_to_week_1_of_next_iso_year() -> None:
    activity = parse_fit(read_fixture("21405677361"))  # 31/12/2025, 18:59 local

    assert (activity.iso_year, activity.iso_week) == (2026, 1)


@pytest.mark.parametrize("activity_id", GARMIN_CONNECT_VALUES)
def test_fixture_keeps_every_point_in_order(activity_id: str) -> None:
    """Every point has a timestamp: all kept, numbered from 1, in time order, aware UTC."""
    activity = parse_fit(read_fixture(activity_id))
    records = activity.records

    assert len(records) == RECORD_COUNTS[activity_id]
    assert activity.skipped_records == 0
    assert [r.index for r in records] == list(range(1, len(records) + 1))
    assert [r.time_utc for r in records] == sorted(r.time_utc for r in records)
    assert all(r.time_utc.utcoffset() == timedelta(0) for r in records)
    assert {r.timer_segment for r in records} == set(range(1, TIMER_STARTS[activity_id] + 1))
    assert {r.lap_index for r in records} == {lap.index for lap in activity.laps}


@pytest.mark.parametrize("activity_id", GARMIN_CONNECT_VALUES)
def test_fixture_points_match_the_laps(activity_id: str) -> None:
    """Spec criterion: for laps of at least 500 m, the points give the lap values back.

    HR: mean weighted by the duration of each point (time since the previous point of the
    same segment), within 1.5 bpm. Distance: cumulative distance at the last point of the
    lap minus at the last point of the previous lap, within 1.5 %.
    """
    activity = parse_fit(read_fixture(activity_id))
    weighted_hr = _weighted_hr_by_lap(activity.records)

    previous_distance = 0.0
    for lap in activity.laps:
        last_point = [r for r in activity.records if r.lap_index == lap.index][-1]
        assert last_point.distance_m is not None
        if lap.distance_m >= 500:
            assert lap.avg_hr is not None
            assert weighted_hr[lap.index] == pytest.approx(lap.avg_hr, abs=1.5)
            distance = last_point.distance_m - previous_distance
            assert distance == pytest.approx(lap.distance_m, rel=0.015)
        previous_distance = last_point.distance_m


def _weighted_hr_by_lap(records: tuple[Record, ...]) -> dict[int, float]:
    """Time-weighted mean HR of each lap; the first point of a segment has no duration."""
    weighted_sums: dict[int, float] = {}
    durations: dict[int, float] = {}
    for previous, point in zip(records, records[1:], strict=False):
        if point.timer_segment != previous.timer_segment:
            continue
        assert point.lap_index is not None and point.heart_rate is not None
        duration = (point.time_utc - previous.time_utc).total_seconds()
        weighted_sums[point.lap_index] = weighted_sums.get(point.lap_index, 0.0) + (
            duration * point.heart_rate
        )
        durations[point.lap_index] = durations.get(point.lap_index, 0.0) + duration
    return {lap: weighted_sums[lap] / durations[lap] for lap in weighted_sums}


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


def test_watch_hr_max_comes_from_the_session_time_in_zone() -> None:
    """The lap time_in_zone messages are ignored, even when listed first."""
    assert _build_activity(fake_messages()).watch_hr_max == 190


def test_no_session_time_in_zone_gives_no_watch_hr_max() -> None:
    messages = fake_messages()
    messages["time_in_zone_mesgs"] = messages["time_in_zone_mesgs"][:1]  # lap message only

    assert _build_activity(messages).watch_hr_max is None


# ---- points (records), on fake messages ----


def at(minutes: float) -> datetime:
    """Instant `minutes` after START."""
    return START + timedelta(minutes=minutes)


def fake_record(time: datetime | None, **overrides: Any) -> dict[str, Any]:
    record = {
        "timestamp": time,
        "heart_rate": 150,
        "enhanced_speed": 3.3,
        "speed": 3.3,
        "distance": 100.0,
    }
    # A field the SDK finds invalid is absent from the dict, never None: drop the None ones.
    return {key: value for key, value in {**record, **overrides}.items() if value is not None}


def timer_event(time: datetime, event_type: str) -> dict[str, Any]:
    return {"timestamp": time, "event": "timer", "event_type": event_type}


def build_records(
    records: list[dict[str, Any]],
    lap_starts: list[datetime] | None = None,
    events: list[dict[str, Any]] | None = None,
) -> tuple[Record, ...]:
    """Records of a fake run with these points, laps (default: one at START) and events."""
    messages = fake_messages()
    messages["record_mesgs"] = records
    messages["lap_mesgs"] = [fake_lap(start) for start in (lap_starts or [START])]
    messages["event_mesgs"] = events or []
    return _build_activity(messages).records


def test_point_at_a_lap_boundary_goes_to_the_lap_that_ends() -> None:
    records = build_records([fake_record(at(5)), fake_record(at(5.1))], lap_starts=[START, at(5)])

    assert [r.lap_index for r in records] == [1, 2]


def test_point_before_the_first_lap_goes_to_lap_1() -> None:
    records = build_records([fake_record(at(-0.5)), fake_record(START)])

    assert [r.lap_index for r in records] == [1, 1]


def test_run_without_lap_gives_points_without_lap() -> None:
    messages = fake_messages()
    messages["lap_mesgs"] = []
    messages["record_mesgs"] = [fake_record(at(1))]

    assert _build_activity(messages).records[0].lap_index is None


def test_a_pause_starts_a_new_timer_segment() -> None:
    """The stop does not change the number; the next start does, from its own instant on."""
    events = [timer_event(START, "start"), timer_event(at(10), "stop_all")]
    events.append(timer_event(at(12), "start"))
    records = build_records(
        [fake_record(at(5)), fake_record(at(10)), fake_record(at(12)), fake_record(at(15))],
        events=events,
    )

    assert [r.timer_segment for r in records] == [1, 1, 2, 2]


def test_point_outside_the_timer_is_kept_with_the_last_start() -> None:
    """Between a stop and the next start (never observed): kept, in the segment before."""
    events = [timer_event(START, "start"), timer_event(at(10), "stop_all")]
    events.append(timer_event(at(12), "start"))
    records = build_records([fake_record(at(11))], events=events)

    assert len(records) == 1
    assert records[0].timer_segment == 1


def test_point_before_the_first_start_is_in_segment_1() -> None:
    records = build_records([fake_record(at(-0.1))], events=[timer_event(START, "start")])

    assert records[0].timer_segment == 1


def test_without_timer_event_every_point_is_in_segment_1() -> None:
    records = build_records([fake_record(at(1)), fake_record(at(20))])

    assert [r.timer_segment for r in records] == [1, 1]


def test_point_fields_are_read_as_found() -> None:
    """enhanced_speed is preferred; a 0 bpm stays 0: cleaning belongs to the analyses."""
    records = build_records([fake_record(at(1), heart_rate=0, enhanced_speed=3.5, speed=3.4)])

    assert records[0] == Record(
        index=1,
        lap_index=1,
        time_utc=at(1),
        timer_segment=1,
        heart_rate=0,
        speed_mps=3.5,
        distance_m=100.0,
    )


def test_speed_is_used_when_enhanced_speed_is_missing() -> None:
    records = build_records([fake_record(at(1), enhanced_speed=None, speed=3.4)])

    assert records[0].speed_mps == 3.4


def test_missing_point_fields_give_none() -> None:
    record = fake_record(at(1), heart_rate=None, enhanced_speed=None, speed=None, distance=None)

    point = build_records([record])[0]

    assert (point.heart_rate, point.speed_mps, point.distance_m) == (None, None, None)


def test_point_without_timestamp_is_skipped_and_counted() -> None:
    """The file is not rejected; the kept points are numbered without gap."""
    messages = fake_messages()
    messages["record_mesgs"] = [fake_record(at(1)), fake_record(None), fake_record(at(2))]

    activity = _build_activity(messages)

    assert [r.index for r in activity.records] == [1, 2]
    assert [r.time_utc for r in activity.records] == [at(1), at(2)]
    assert activity.skipped_records == 1


def test_points_are_sorted_by_time_before_numbering() -> None:
    """Two points at the same instant are both kept, in file order."""
    records = build_records(
        [
            fake_record(at(2), heart_rate=152),
            fake_record(at(1), heart_rate=150),
            fake_record(at(2), heart_rate=151),
        ]
    )

    assert [r.index for r in records] == [1, 2, 3]
    assert [r.heart_rate for r in records] == [150, 152, 151]


def test_run_without_any_point_is_accepted() -> None:
    activity = _build_activity(fake_messages())

    assert activity.records == ()
    assert activity.skipped_records == 0
