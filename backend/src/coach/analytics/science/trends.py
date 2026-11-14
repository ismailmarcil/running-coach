"""Trends over time on dated values (science.md §12): 4-week average and Theil-Sen line.

Pure functions: no database, no configuration, nothing specific to the EF. The caller
chooses the values, the thresholds and what to show.
"""

import statistics
from collections.abc import Sequence
from datetime import date, timedelta
from itertools import combinations


def rolling_mean(
    points: Sequence[tuple[date, float]], window_days: int, min_points: int
) -> list[float | None]:
    """For each (date, value), the mean of the values dated in (date - window, date].

    The point itself is included, and so are the other points of the same day. A plain
    mean, one value per point: these are runs, not a time series. None when the window
    holds fewer than `min_points` values (a gap in the line). Order of the input is kept.
    """
    window = timedelta(days=window_days)
    means: list[float | None] = []
    for day, _ in points:
        in_window = [value for other_day, value in points if day - window < other_day <= day]
        means.append(statistics.mean(in_window) if len(in_window) >= min_points else None)
    return means


def theil_sen(points: Sequence[tuple[float, float]]) -> tuple[float, float]:
    """Theil-Sen line through (x, y) points: (slope, intercept).

    Slope = median of the slopes of every pair of points with different x.
    Intercept = median of (y - slope * x), one value per point.
    Raises ValueError when no two points have different x.
    """
    slopes = [(y2 - y1) / (x2 - x1) for (x1, y1), (x2, y2) in combinations(points, 2) if x1 != x2]
    if not slopes:
        raise ValueError("Theil-Sen needs two points with different x")
    slope = statistics.median(slopes)
    intercept = statistics.median(y - slope * x for x, y in points)
    return slope, intercept


def change_pct(first: float, last: float) -> float:
    """Change from `first` to `last`, in % of `first`."""
    return (last - first) / first * 100
