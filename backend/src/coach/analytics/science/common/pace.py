"""Pace, the one way the API turns a distance and a duration into s/km.

Pure: used for the activity cards, the laps and the points of the EF series.
"""


def pace_s_per_km(distance_m: float, duration_s: float) -> float | None:
    """Average pace in s/km, None when there is no distance (avoids a division by 0)."""
    if distance_m <= 0:
        return None
    return duration_s / distance_m * 1000
