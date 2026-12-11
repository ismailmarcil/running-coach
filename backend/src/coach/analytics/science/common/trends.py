"""Trends over time on dated values (science.md §9): 4-week average, Theil-Sen line, its
confidence interval and the verdict.

Pure functions: no database, no configuration, nothing specific to the EF. The caller
chooses the values, the thresholds and what to show.
"""

import math
import statistics
from collections.abc import Sequence
from datetime import date, timedelta
from enum import StrEnum
from itertools import combinations


class TrendVerdict(StrEnum):
    """Reading of the confidence interval of the trend (science.md §9)."""

    IMPROVING = "improving"  # the whole interval is above 0
    DECLINING = "declining"  # the whole interval is below 0
    UNCLEAR = "unclear"  # the interval contains 0: the change could still be noise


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
    slope = statistics.median(_pairwise_slopes(points))
    intercept = statistics.median(y - slope * x for x, y in points)
    return slope, intercept


def sen_slope_interval(points: Sequence[tuple[float, float]], z: float) -> tuple[float, float]:
    """Confidence interval of the Theil-Sen slope (Sen 1968): (low, high).

    The N pairwise slopes are sorted. With n points and
    C = z * sqrt(n(n - 1)(2n + 5) / 18), the bounds are the slopes of rank (N - C) / 2 and
    (N + C) / 2 + 1, ranks counted from 1, rounded to the nearest integer and kept within
    1..N. z = 1.96 for 95 %. Raises ValueError when no two points have different x.
    """
    slopes = sorted(_pairwise_slopes(points))
    n = len(points)
    count = len(slopes)  # N: below n(n - 1) / 2 when some points share their x
    c = z * math.sqrt(n * (n - 1) * (2 * n + 5) / 18)
    low_rank = _clamp(round((count - c) / 2), 1, count)
    high_rank = _clamp(round((count + c) / 2 + 1), 1, count)
    return slopes[low_rank - 1], slopes[high_rank - 1]


def trend_verdict(low: float, high: float) -> TrendVerdict:
    """Verdict from the bounds of the interval (slopes, or changes in %: same signs)."""
    if low > 0:
        return TrendVerdict.IMPROVING
    if high < 0:
        return TrendVerdict.DECLINING
    return TrendVerdict.UNCLEAR


def change_pct(first: float, last: float) -> float:
    """Change from `first` to `last`, in % of `first`."""
    return (last - first) / first * 100


def line_change_pct(slope: float, intercept: float, span: float) -> float:
    """Change along a line from x = 0 to x = span, in % of the line at x = 0.

    With x = days since the first run: the change over the period of the Theil-Sen line,
    and of each bound of its interval (same intercept, the slope of the bound).
    """
    return change_pct(intercept, intercept + slope * span)


def _pairwise_slopes(points: Sequence[tuple[float, float]]) -> list[float]:
    """Slopes of every pair of points with different x; ValueError when there is none."""
    slopes = [(y2 - y1) / (x2 - x1) for (x1, y1), (x2, y2) in combinations(points, 2) if x1 != x2]
    if not slopes:
        raise ValueError("Theil-Sen needs two points with different x")
    return slopes


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(value, high))
