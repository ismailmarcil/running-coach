"""Turn the bytes of a FIT file into domain objects.

Pure: no file, network, database or configuration. The only module that imports garmin_fit_sdk.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from garmin_fit_sdk import Decoder, Stream

from coach.domain.models import Lap, ParsedActivity
from coach.parsing.errors import FitParseError, NotRunningError

FIT_EPOCH = datetime(1989, 12, 31, tzinfo=UTC)  # FIT timestamps count seconds from this date

Message = dict[str, Any]  # one decoded FIT message: field name -> value
Messages = dict[str, list[Message]]  # all messages, grouped by type ("session_mesgs", ...)


def parse_fit(data: bytes) -> ParsedActivity:
    """Parse one running activity from the raw bytes of a FIT file."""
    return _build_activity(_decode(data))


def _decode(data: bytes) -> Messages:
    """Run the FIT SDK on the bytes. Any decoding error rejects the file."""
    messages, errors = Decoder(Stream.from_byte_array(bytearray(data))).read()
    if errors:
        raise FitParseError(f"Invalid FIT file: {errors[0]}")
    return messages


def _build_activity(messages: Messages) -> ParsedActivity:
    """Map decoded messages to a ParsedActivity (kept apart from _decode to test with fakes)."""
    sessions = messages.get("session_mesgs", [])
    if len(sessions) != 1:
        raise FitParseError(f"Expected 1 session, found {len(sessions)}")
    session = sessions[0]
    if session.get("sport") != "running":
        raise NotRunningError(f"Not a run: sport={session.get('sport')}")

    file_id = _first(messages, "file_id_mesgs")
    start_time_utc = _required(session, "start_time")
    local_offset = _local_offset(_first(messages, "activity_mesgs"))
    lap_messages = sorted(messages.get("lap_mesgs", []), key=lambda m: _required(m, "start_time"))

    return ParsedActivity(
        device_serial=file_id.get("serial_number"),
        time_created=_required(file_id, "time_created"),
        sport=session["sport"],
        sub_sport=session.get("sub_sport"),
        start_time_utc=start_time_utc,
        start_time_local=(start_time_utc + local_offset).replace(tzinfo=None),
        distance_m=_required(session, "total_distance"),
        timer_time_s=_required(session, "total_timer_time"),
        elapsed_time_s=_required(session, "total_elapsed_time"),
        avg_speed_mps=_avg_speed(session),
        avg_hr=session.get("avg_heart_rate"),
        max_hr=session.get("max_heart_rate"),
        watch_hr_max=_watch_hr_max(messages),
        laps=tuple(_build_lap(index, m) for index, m in enumerate(lap_messages, start=1)),
    )


def _build_lap(index: int, lap: Message) -> Lap:
    return Lap(
        index=index,
        start_time_utc=_required(lap, "start_time"),
        end_time_utc=_required(lap, "timestamp"),
        distance_m=_required(lap, "total_distance"),
        timer_time_s=_required(lap, "total_timer_time"),
        elapsed_time_s=_required(lap, "total_elapsed_time"),
        avg_speed_mps=_avg_speed(lap),
        avg_hr=lap.get("avg_heart_rate"),
        max_hr=lap.get("max_heart_rate"),
        trigger=lap.get("lap_trigger"),
        ascent_m=_optional_float(lap.get("total_ascent")),
        descent_m=_optional_float(lap.get("total_descent")),
    )


def _watch_hr_max(messages: Messages) -> int | None:
    """Maximum heart rate set in the watch, from the time_in_zone message of the session.

    The file also has one time_in_zone per lap (same setting): only the session one is read.
    """
    for message in messages.get("time_in_zone_mesgs", []):
        if message.get("reference_mesg") == "session":
            return message.get("max_heart_rate")
    return None


def _local_offset(activity: Message) -> timedelta:
    """Local time minus UTC, as recorded by the watch (e.g. +1 h in Paris in winter).

    `local_timestamp` is an int (seconds since FIT_EPOCH, in local time), while
    `timestamp` is already an aware UTC datetime: the difference is the offset.
    """
    local_wall_clock = FIT_EPOCH + timedelta(seconds=_required(activity, "local_timestamp"))
    return local_wall_clock - _required(activity, "timestamp")


def _avg_speed(message: Message) -> float | None:
    """Prefer enhanced_avg_speed (larger range) when the watch provides it."""
    enhanced = message.get("enhanced_avg_speed")
    return enhanced if enhanced is not None else message.get("avg_speed")


def _optional_float(value: int | float | None) -> float | None:
    """Domain type for an optional value stored as an integer in the FIT file (e.g. ascent)."""
    return None if value is None else float(value)


def _first(messages: Messages, key: str) -> Message:
    """First message of a type that must be present (file_id, activity)."""
    found = messages.get(key, [])
    if not found:
        raise FitParseError(f"Missing message: {key}")
    return found[0]


def _required(message: Message, field: str) -> Any:
    """Value of a field that must be present, else FitParseError (never a bare KeyError)."""
    value = message.get(field)
    if value is None:
        raise FitParseError(f"Missing field: {field}")
    return value
