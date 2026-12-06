"""Unit tests for the computed properties of ParsedActivity (local date, ISO week, heart rate).

Objects are built by hand: no FIT file involved.
"""

import dataclasses
from datetime import UTC, date, datetime

import pytest

from coach.domain.models import ParsedActivity


def make_activity(
    start_time_utc: datetime,
    start_time_local: datetime,
    avg_hr: int | None = 150,
) -> ParsedActivity:
    """ParsedActivity with plausible values; only the fields under test vary."""
    return ParsedActivity(
        device_serial=123,
        time_created=start_time_utc,
        sport="running",
        sub_sport="generic",
        start_time_utc=start_time_utc,
        start_time_local=start_time_local,
        distance_m=10_000.0,
        timer_time_s=3_000.0,
        elapsed_time_s=3_100.0,
        avg_speed_mps=3.33,
        avg_hr=avg_hr,
        max_hr=None if avg_hr is None else 170,
        watch_hr_max=None,
        laps=(),
        records=(),
        skipped_records=0,
    )


def test_monday_just_after_midnight_local_belongs_to_monday_week() -> None:
    """Sunday 22:30 UTC is Monday 00:30 in Paris (summer): the local date decides, not UTC."""
    activity = make_activity(
        start_time_utc=datetime(2026, 10, 18, 22, 30, tzinfo=UTC),  # Sunday, ISO week 42
        start_time_local=datetime(2026, 10, 19, 0, 30),  # Monday, ISO week 43
    )

    assert activity.local_date == date(2026, 10, 19)
    assert (activity.iso_year, activity.iso_week) == (2026, 43)


def test_december_31_can_belong_to_week_1_of_next_iso_year() -> None:
    """31/12/2025 is a Wednesday: its week holds the first Thursday of 2026, so it is 2026-W1."""
    activity = make_activity(
        start_time_utc=datetime(2025, 12, 31, 17, 59, tzinfo=UTC),
        start_time_local=datetime(2025, 12, 31, 18, 59),
    )

    assert activity.local_date.year == 2025
    assert (activity.iso_year, activity.iso_week) == (2026, 1)


def test_january_1_can_belong_to_week_53_of_previous_iso_year() -> None:
    """01/01/2027 is a Friday: it still belongs to the last ISO week of 2026 (week 53)."""
    activity = make_activity(
        start_time_utc=datetime(2027, 1, 1, 9, 0, tzinfo=UTC),
        start_time_local=datetime(2027, 1, 1, 10, 0),
    )

    assert (activity.iso_year, activity.iso_week) == (2026, 53)


def test_has_hr_is_true_with_average_heart_rate() -> None:
    activity = make_activity(datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 1), avg_hr=150)

    assert activity.has_hr


def test_has_hr_is_false_without_average_heart_rate() -> None:
    activity = make_activity(datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 1), avg_hr=None)

    assert not activity.has_hr


def test_parsed_activity_is_immutable() -> None:
    activity = make_activity(datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 1))

    with pytest.raises(dataclasses.FrozenInstanceError):
        activity.distance_m = 0.0  # type: ignore[misc]
