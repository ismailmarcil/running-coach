"""Unit tests for the pace (analytics/science/common/pace.py)."""

from coach.analytics.science.common.pace import pace_s_per_km


def test_pace_is_duration_over_distance_in_seconds_per_km() -> None:
    assert pace_s_per_km(distance_m=5000.0, duration_s=1650.0) == 330.0  # 5:30 /km


def test_pace_is_none_without_distance() -> None:
    assert pace_s_per_km(distance_m=0.0, duration_s=300.0) is None
