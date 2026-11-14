"""Unit tests for the trends over time (science.md §12): 4-week average, Theil-Sen line,
change in %. Every expected value is computed by hand in the comments."""

from datetime import date, timedelta

import pytest

from coach.analytics.science.trends import change_pct, rolling_mean, theil_sen

DAY_0 = date(2026, 10, 1)


def day(offset: int) -> date:
    return DAY_0 + timedelta(days=offset)


# --- 4-week average (science.md §12.1) --------------------------------------------------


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


# --- Theil-Sen line (science.md §12.2) --------------------------------------------------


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


# --- Change over the period (science.md §12.2) -------------------------------------------


@pytest.mark.parametrize(
    ("first", "last", "expected"),
    [(1.0, 1.05, 5.0), (1.0, 0.98, -2.0), (1.1, 1.1, 0.0)],
)
def test_change_in_percent_of_the_first_value(first: float, last: float, expected: float) -> None:
    assert change_pct(first, last) == pytest.approx(expected)
