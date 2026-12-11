"""Unit tests for the trends over time (science.md §9): 4-week average, Theil-Sen line,
change in %, confidence interval and verdict. Every expected value is computed by hand
in the comments."""

from datetime import date, timedelta

import pytest

from coach.analytics.science.common.trends import (
    TrendVerdict,
    change_pct,
    line_change_pct,
    rolling_mean,
    sen_slope_interval,
    theil_sen,
    trend_verdict,
)

DAY_0 = date(2026, 10, 1)


def day(offset: int) -> date:
    return DAY_0 + timedelta(days=offset)


# --- 4-week average (science.md §9) ----------------------------------------------------


def test_the_rolling_mean_covers_the_window_and_the_point_itself() -> None:
    points = [
        (day(0), 1.0),
        (day(27), 2.0),  # still within 28 days of day 0
        (day(28), 3.0),  # day 0 has left the window
    ]

    assert rolling_mean(points, 28, min_points=1) == [1.0, 1.5, 2.5]


def test_points_of_the_same_day_share_the_same_mean_whatever_their_order() -> None:
    points = [(day(0), 1.0), (day(0), 2.0)]

    assert rolling_mean(points, 28, min_points=1) == [1.5, 1.5]
    assert rolling_mean(list(reversed(points)), 28, min_points=1) == [1.5, 1.5]


def test_a_window_with_too_few_points_gives_a_gap() -> None:
    # Windows of 1, 2, 3 then 3 points (day 0 has left the last one): (2 + 3 + 4) / 3 = 3.
    points = [(day(0), 1.0), (day(10), 2.0), (day(20), 3.0), (day(30), 4.0)]

    assert rolling_mean(points, 28, min_points=3) == [None, None, 2.0, 3.0]


# --- Theil-Sen line (science.md §9) ----------------------------------------------------


def test_points_on_a_line_give_that_line() -> None:
    points = [(float(x), 1.0 + 0.01 * x) for x in range(5)]

    slope, intercept = theil_sen(points)

    assert slope == pytest.approx(0.01)
    assert intercept == pytest.approx(1.0)


def test_noisy_points_give_the_medians() -> None:
    # 6 pairwise slopes: 0.03, 0.005, 0.0167, -0.02, 0.01, 0.04.
    # Sorted, the two in the middle are 0.01 and 0.0167: slope = 0.0133 (= 0.04 / 3).
    # y - slope × x: 1.0, 1.0167, 0.9833, 1.01. Middle two: 1.0 and 1.01: intercept = 1.005.
    points = [(0.0, 1.00), (1.0, 1.03), (2.0, 1.01), (3.0, 1.05)]

    slope, intercept = theil_sen(points)

    assert slope == pytest.approx(0.04 / 3)
    assert intercept == pytest.approx(1.005)


def least_squares_slope(points: list[tuple[float, float]]) -> float:
    """Ordinary least squares slope, only to compare with Theil-Sen."""
    n = len(points)
    mean_x = sum(x for x, _ in points) / n
    mean_y = sum(y for _, y in points) / n
    covariance = sum((x - mean_x) * (y - mean_y) for x, y in points)
    return covariance / sum((x - mean_x) ** 2 for x, _ in points)


def test_an_aberrant_last_point_barely_moves_the_line_unlike_least_squares() -> None:
    # 9 runs on the line 1 + 0.01x, then a very bad last run (heat, hills): 0.5 at x = 9.
    # 45 pairs: the 9 with the last run have a negative slope, the 36 others 0.01.
    # The median (23rd value) is 0.01; y - slope × x is 1.0 for 9 points out of 10.
    points = [(float(x), 1.0 + 0.01 * x) for x in range(9)] + [(9.0, 0.5)]

    slope, intercept = theil_sen(points)

    assert slope == pytest.approx(0.01)
    assert intercept == pytest.approx(1.0)
    # Least squares: -0.0222, the trend even changes sign.
    assert least_squares_slope(points) == pytest.approx(-0.0222, abs=0.0001)


def test_pairs_of_the_same_day_are_left_out() -> None:
    # The pair (0, 1.0)-(0, 2.0) is skipped; the two others: 0.1 and -0.4, median -0.15.
    # y - slope × x: 1.0, 2.0, 1.2 + 0.3 = 1.5: intercept 1.5.
    slope, intercept = theil_sen([(0.0, 1.0), (0.0, 2.0), (2.0, 1.2)])

    assert slope == pytest.approx(-0.15)
    assert intercept == pytest.approx(1.5)


@pytest.mark.parametrize(
    "points",
    [[(0.0, 1.0)], [(0.0, 1.0), (0.0, 1.1)]],
    ids=["one point", "same day only"],
)
def test_without_two_different_x_there_is_no_line(points: list[tuple[float, float]]) -> None:
    with pytest.raises(ValueError):
        theil_sen(points)


# --- Change over the period (science.md §9) ---------------------------------------------


@pytest.mark.parametrize(
    ("first", "last", "expected"),
    [(1.0, 1.05, 5.0), (1.0, 0.98, -2.0), (1.1, 1.1, 0.0)],
)
def test_change_in_percent_of_the_first_value(first: float, last: float, expected: float) -> None:
    assert change_pct(first, last) == pytest.approx(expected)


def test_the_change_along_a_line_is_in_percent_of_its_start() -> None:
    # Line at x = 0: 1.0; at x = 10: 1.0 + 0.01 × 10 = 1.1, so +10 %.
    assert line_change_pct(0.01, 1.0, 10) == pytest.approx(10.0)
    assert line_change_pct(-0.01, 1.0, 10) == pytest.approx(-10.0)


# --- Confidence interval and verdict (science.md §9) -----------------------------------
#
# With n = 5: N = 10 pairwise slopes and C = 1.96 × √(5 × 4 × 15 / 18) = 1.96 × 4.082
# = 8.002. Ranks (10 − 8.002) / 2 = 0.999 → 1 and (10 + 8.002) / 2 + 1 = 10.001 → 10:
# with 5 runs, the interval goes from the smallest to the largest pairwise slope.


def test_runs_always_rising_give_an_interval_above_0_and_improving() -> None:
    # Slopes: (0,1) 0.02, (0,2) 0.015, (0,3) 0.02, (0,4) 0.0175, (1,2) 0.01, (1,3) 0.02,
    # (1,4) 0.0167, (2,3) 0.03, (2,4) 0.02, (3,4) 0.01. Smallest 0.01, largest 0.03.
    points = [(0.0, 1.00), (1.0, 1.02), (2.0, 1.03), (3.0, 1.06), (4.0, 1.07)]

    low, high = sen_slope_interval(points, 1.96)

    assert (low, high) == (pytest.approx(0.01), pytest.approx(0.03))
    assert trend_verdict(low, high) == TrendVerdict.IMPROVING


def test_one_falling_pair_puts_0_in_the_interval_and_the_verdict_is_unclear() -> None:
    # Slopes: (0,1) 0.03, (0,2) 0.005, (0,3) 0.0133, (0,4) 0.0125, (1,2) -0.02,
    # (1,3) 0.005, (1,4) 0.0067, (2,3) 0.03, (2,4) 0.02, (3,4) 0.01. Smallest -0.02 (the
    # dip of x = 2), largest 0.03. The median slope is positive, the verdict is not.
    points = [(0.0, 1.00), (1.0, 1.03), (2.0, 1.01), (3.0, 1.04), (4.0, 1.05)]

    low, high = sen_slope_interval(points, 1.96)

    assert (low, high) == (pytest.approx(-0.02), pytest.approx(0.03))
    assert theil_sen(points)[0] > 0
    assert trend_verdict(low, high) == TrendVerdict.UNCLEAR


def test_with_more_runs_the_bounds_are_ranks_inside_the_sorted_slopes() -> None:
    # y = x² for x = 0..9: the slope of the pair (i, j) is i + j. N = 45 and
    # C = 1.96 × √(10 × 9 × 25 / 18) = 1.96 × 11.180 = 21.913. Ranks (45 − 21.913) / 2
    # = 11.54 → 12 and (45 + 21.913) / 2 + 1 = 34.46 → 34. Sums sorted, counted: up to
    # 5 there are 9 of them, 6 is ranks 10 to 12; up to 11 there are 33, 12 is ranks 34
    # to 36. So the interval is (6, 12), not the extremes (1, 17).
    points = [(float(x), float(x * x)) for x in range(10)]

    assert sen_slope_interval(points, 1.96) == (6.0, 12.0)


def test_ranks_are_kept_within_the_slopes() -> None:
    # n = 2: N = 1, C = 1.96. Ranks round(−0.48) = 0 → 1 and round(2.48) = 2 → 1.
    assert sen_slope_interval([(0.0, 1.0), (1.0, 1.5)], 1.96) == (0.5, 0.5)


def test_the_interval_needs_two_different_x() -> None:
    with pytest.raises(ValueError):
        sen_slope_interval([(0.0, 1.0), (0.0, 1.1)], 1.96)


@pytest.mark.parametrize(
    ("low", "high", "verdict"),
    [
        (0.01, 0.03, TrendVerdict.IMPROVING),
        (-0.03, -0.01, TrendVerdict.DECLINING),
        (-0.02, 0.03, TrendVerdict.UNCLEAR),
        (0.0, 0.03, TrendVerdict.UNCLEAR),  # 0 is not "above 0"
        (-0.03, 0.0, TrendVerdict.UNCLEAR),
    ],
)
def test_the_verdict_reads_the_sign_of_both_bounds(
    low: float, high: float, verdict: TrendVerdict
) -> None:
    assert trend_verdict(low, high) == verdict
