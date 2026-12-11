"""Unit tests for the speed by heart-rate band, from points to stretches (science.md §14,
steps 1 to 4), on synthetic points. Expected values are computed by hand."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from coach.analytics.science.common.parameters import SpeedByHrBandParameters
from coach.analytics.science.speed_by_hr_band.stretches import (
    Point,
    Slice,
    is_stable,
    kept_stretches,
    mean_hr_bpm,
    piece_slices,
    piece_stretches,
    run_slices,
    run_stretches,
    slice_speed_mps,
    split_into_pieces,
    warmup_end_utc,
)
from coach.domain.models import Record

PARAMS = SpeedByHrBandParameters()
NO_WARMUP = replace(PARAMS, warmup_s=0)
T0 = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def record(
    seconds: float,
    heart_rate: int | None = 150,
    distance_m: float | None = None,
    segment: int = 1,
    speed_mps: float | None = None,
) -> Record:
    # Default distance: 2.5 m/s since the start.
    return Record(
        index=0,
        lap_index=1,
        time_utc=at(seconds),
        timer_segment=segment,
        heart_rate=heart_rate,
        speed_mps=speed_mps,
        distance_m=2.5 * seconds if distance_m is None else distance_m,
    )


def steady(start_s: int, end_s: int, step_s: int = 4, segment: int = 1) -> list[Record]:
    return [record(s, segment=segment) for s in range(start_s, end_s + 1, step_s)]


def point(seconds: float, heart_rate: int, distance_m: float = 0.0) -> Point:
    return Point(at(seconds), heart_rate, distance_m)


# --- Speed and heart rate of a slice ---------------------------------------------------


def test_the_speed_of_a_slice_is_its_distance_over_its_duration() -> None:
    assert slice_speed_mps(150.0, 60.0) == 2.5


def test_the_recorded_speed_is_not_used() -> None:
    # Recorded speed 9 m/s, but the distance grows by 2.5 m/s.
    records = [record(s, speed_mps=9.0) for s in range(0, 61, 4)]

    [[only]] = run_slices(records, NO_WARMUP)

    assert slice_speed_mps(only.distance_m, only.duration_s) == pytest.approx(2.5)


def test_the_heart_rate_is_linear_between_points_and_weighted_by_time() -> None:
    # 0-10 s: 100 -> 120, mean 110 over 10 s; 10-40 s: 120 -> 120 over 30 s.
    # (110 * 10 + 120 * 30) / 40 = 117.5
    points = [point(0, 100), point(10, 120), point(40, 120)]

    assert mean_hr_bpm(points) == 117.5


# --- Slices ----------------------------------------------------------------------------


def test_a_slice_ends_at_the_first_point_at_least_60_s_after_its_start() -> None:
    # Points every 8 s: 0, 8, ..., 56, 64, ..., 120, 128. First slice 0 -> 64 (56 < 60),
    # second 64 -> 128.
    piece = [point(s, 150, 2.5 * s) for s in range(0, 129, 8)]

    slices = piece_slices(piece, PARAMS)

    assert [(s.start_utc, s.duration_s) for s in slices] == [(at(0), 64.0), (at(64), 64.0)]
    assert slices[0].distance_m == 160.0


def test_a_point_exactly_60_s_later_ends_the_slice() -> None:
    piece = [point(s, 150) for s in (0, 30, 60, 90)]

    assert [s.duration_s for s in piece_slices(piece, PARAMS)] == [60.0]


def test_a_last_part_shorter_than_60_s_gives_no_slice() -> None:
    piece = [point(s, 150) for s in range(0, 100, 4)]  # 0 -> 96 s: one slice, 36 s left

    assert len(piece_slices(piece, PARAMS)) == 1


# --- Cuts ------------------------------------------------------------------------------


def test_a_gap_of_more_than_30_s_cuts_and_a_gap_of_30_s_does_not() -> None:
    records = [record(0), record(30), record(61), record(65)]

    pieces = split_into_pieces(records, PARAMS)

    assert [[p.time_utc for p in piece] for piece in pieces] == [[at(0), at(30)], [at(61), at(65)]]


def test_a_change_of_timer_segment_cuts() -> None:
    records = [record(0), record(4), record(8, segment=2), record(12, segment=2)]

    assert [len(piece) for piece in split_into_pieces(records, PARAMS)] == [2, 2]


def test_points_without_heart_rate_or_distance_or_with_a_heart_rate_of_0_are_ignored() -> None:
    records = [
        record(0),
        record(4, heart_rate=None),
        record(8, heart_rate=0),
        record(12),
    ]
    records.insert(3, replace(record(10), distance_m=None))

    [piece] = split_into_pieces(records, PARAMS)

    assert [p.time_utc for p in piece] == [at(0), at(12)]


def test_ignored_points_can_open_a_gap_that_cuts() -> None:
    records = [record(0), *[record(s, heart_rate=None) for s in range(4, 40, 4)], record(40)]

    assert len(split_into_pieces(records, PARAMS)) == 2


# --- Warm-up (timer time) --------------------------------------------------------------


def test_without_pause_the_warmup_ends_10_minutes_after_the_first_point() -> None:
    assert warmup_end_utc(steady(0, 900), PARAMS) == at(600)


def test_a_pause_moves_the_end_of_the_warmup() -> None:
    # 5 min of timer, a 5 min pause (300 -> 600 s), then running again: 10 min of timer
    # time are reached at 600 + 300 = 900 s.
    records = steady(0, 300) + steady(600, 1200, segment=2)

    assert warmup_end_utc(records, PARAMS) == at(900)


def test_points_without_heart_rate_still_count_in_the_timer_time() -> None:
    records = [record(s, heart_rate=None) for s in range(0, 601, 4)] + steady(604, 700)

    assert warmup_end_utc(records, PARAMS) == at(600)


def test_a_run_shorter_than_the_warmup_has_no_slice() -> None:
    records = steady(0, 596)

    assert warmup_end_utc(records, PARAMS) is None
    assert run_slices(records, PARAMS) == []


def test_slices_starting_in_the_warmup_are_left_out() -> None:
    # Points every 4 s from 0 to 900 s: slices start at 0, 60, ..., 840. Those starting
    # before 600 s are left out; the one starting at 600 s exactly is kept.
    [slices] = run_slices(steady(0, 900), PARAMS)

    assert [s.start_utc for s in slices] == [at(600), at(660), at(720), at(780), at(840)]


def test_run_slices_returns_one_list_per_piece() -> None:
    # Two timer segments, each long enough for slices after the warm-up.
    records = steady(0, 720) + steady(1000, 1180, segment=2)

    pieces = run_slices(records, PARAMS)

    assert [len(p) for p in pieces] == [2, 3]


# --- Stretches -------------------------------------------------------------------------


def slice_at(start_s: float, speed_mps: float, duration_s: float = 60.0) -> Slice:
    return Slice(at(start_s), duration_s, speed_mps * duration_s, 150.0)


def speeds(slices: list[Slice]) -> list[float]:
    return [s.distance_m / s.duration_s for s in slices]


def test_a_constant_pace_gives_one_stretch_without_its_first_slice() -> None:
    # Slices start at 600, 660, ..., 1140 s (10 slices): one stretch, the first removed.
    [stretch] = run_stretches(steady(0, 1200), PARAMS)

    assert [s.start_utc for s in stretch] == [at(t) for t in range(660, 1141, 60)]


def test_a_slice_more_than_5_percent_away_starts_a_new_stretch() -> None:
    slices = [slice_at(0, 2.5), slice_at(60, 2.5), slice_at(120, 2.7)]  # 2.7: +8 %

    assert [speeds(s) for s in piece_stretches(slices, PARAMS)] == [[2.5, 2.5], [2.7]]


def test_a_slice_exactly_5_percent_away_stays_in_the_stretch() -> None:
    assert is_stable(2.625, 2.5, PARAMS)  # +5 % exactly
    assert not is_stable(2.63, 2.5, PARAMS)


def test_the_range_is_around_the_running_mean_not_the_previous_slice() -> None:
    # 2.6 is 4 % above 2.5: kept, mean 2.55. 2.7 is 3.8 % above the previous slice but
    # 5.9 % above the mean: a new stretch.
    slices = [slice_at(0, 2.5), slice_at(60, 2.6), slice_at(120, 2.7)]

    assert [len(s) for s in piece_stretches(slices, PARAMS)] == [2, 1]


def test_the_running_mean_is_weighted_by_duration() -> None:
    # 2.5 m/s for 60 s, then 2.6 m/s for 240 s (4 % above: kept). Weighted mean:
    # (150 + 624) / 300 = 2.58; simple mean: 2.55. 2.69 is 4.3 % above 2.58 (kept),
    # but would be 5.5 % above 2.55.
    slices = [slice_at(0, 2.5), slice_at(60, 2.6, duration_s=240), slice_at(300, 2.69)]

    assert [len(s) for s in piece_stretches(slices, PARAMS)] == [3]


def test_a_stretch_of_3_min_59_is_dropped_and_one_of_4_min_is_kept() -> None:
    short = [slice_at(i * 59.75, 2.5, duration_s=59.75) for i in range(4)]  # 239 s
    exact = [slice_at(i * 60, 2.5) for i in range(4)]  # 240 s

    kept = kept_stretches([short, exact], PARAMS)

    assert kept == [exact[1:]]


def test_a_stretch_never_crosses_a_cut() -> None:
    # Same pace on both sides of a change of timer segment: two stretches. First piece:
    # slices 600-900 s (5, 300 s); second piece: 904-1144 s (4, 240 s).
    records = steady(0, 900) + steady(904, 1200, segment=2)

    assert [len(s) for s in run_stretches(records, PARAMS)] == [4, 3]
