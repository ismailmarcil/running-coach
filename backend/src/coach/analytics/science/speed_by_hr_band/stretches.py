"""Speed by heart-rate band, from the points of one run to its stretches (science.md §14,
steps 1 to 4). Pure: no database, no configuration.

Each calculation (speed and heart rate of a slice, stability) is its own function, so that
it can be replaced without touching the rest.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from coach.analytics.science.common.parameters import SpeedByHrBandParameters
from coach.domain.models import Record


@dataclass(frozen=True)
class Point:
    """A point kept for the analysis: it has a heart rate (not 0) and a distance."""

    time_utc: datetime
    heart_rate: int
    distance_m: float  # cumulative from the start


@dataclass(frozen=True)
class Slice:
    """About 60 s of a run, between two points (science.md §14, step 2)."""

    start_utc: datetime
    duration_s: float
    distance_m: float  # difference of the cumulative distance: may be negative, not fixed
    mean_hr_bpm: float


def _seconds(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds()


def slice_speed_mps(distance_m: float, duration_s: float) -> float:
    """Speed of a slice: its distance over its duration (never the recorded speed)."""
    return distance_m / duration_s


def mean_hr_bpm(points: Sequence[Point]) -> float:
    """Time-weighted mean heart rate, linear between consecutive points (trapezoid).

    Needs at least two points at different times.
    """
    area = sum(
        (a.heart_rate + b.heart_rate) / 2 * _seconds(a.time_utc, b.time_utc)
        for a, b in zip(points, points[1:], strict=False)
    )
    return area / _seconds(points[0].time_utc, points[-1].time_utc)


def warmup_end_utc(records: Sequence[Record], params: SpeedByHrBandParameters) -> datetime | None:
    """Instant at which the timer time reaches the warm-up, or None if it never does.

    Timer time = time since the first point minus the pauses; a pause is the gap between
    the last point of a timer segment and the first point of the next. All points count,
    with or without heart rate or distance: this is a property of the timer.
    """
    if not records:
        return None
    if params.warmup_s <= 0:
        return records[0].time_utc
    timer_s = 0.0
    for previous, current in zip(records, records[1:], strict=False):
        if current.timer_segment != previous.timer_segment:
            continue  # a pause: the timer was stopped
        gap_s = _seconds(previous.time_utc, current.time_utc)
        if timer_s + gap_s >= params.warmup_s:
            return previous.time_utc + timedelta(seconds=params.warmup_s - timer_s)
        timer_s += gap_s
    return None


def split_into_pieces(
    records: Sequence[Record], params: SpeedByHrBandParameters
) -> list[list[Point]]:
    """Points with heart rate and distance, cut at every change of timer segment and at
    every gap of more than max_point_gap_s between two kept points (§14, step 1)."""
    pieces: list[list[Point]] = []
    current: list[Point] = []
    current_segment = 0
    for record in records:
        if not record.heart_rate or record.distance_m is None:
            continue  # no heart rate, a heart rate of 0 (no reading), or no distance
        point = Point(record.time_utc, record.heart_rate, record.distance_m)
        if current and (
            record.timer_segment != current_segment
            or _seconds(current[-1].time_utc, point.time_utc) > params.max_point_gap_s
        ):
            pieces.append(current)
            current = []
        current.append(point)
        current_segment = record.timer_segment
    if current:
        pieces.append(current)
    return pieces


def make_slice(points: Sequence[Point]) -> Slice:
    """The slice between the first and the last of these points."""
    first, last = points[0], points[-1]
    return Slice(
        start_utc=first.time_utc,
        duration_s=_seconds(first.time_utc, last.time_utc),
        distance_m=last.distance_m - first.distance_m,
        mean_hr_bpm=mean_hr_bpm(points),
    )


def piece_slices(piece: Sequence[Point], params: SpeedByHrBandParameters) -> list[Slice]:
    """Consecutive slices of a piece: each ends at the first point at least slice_s after
    its start, which is also the start of the next one. A last part shorter than slice_s
    gives no slice."""
    slices: list[Slice] = []
    start = 0
    for end in range(1, len(piece)):
        if _seconds(piece[start].time_utc, piece[end].time_utc) >= params.slice_s:
            slices.append(make_slice(piece[start : end + 1]))
            start = end
    return slices


def run_slices(records: Sequence[Record], params: SpeedByHrBandParameters) -> list[list[Slice]]:
    """The slices of one run, one list per piece, without those starting in the warm-up
    (science.md §14, steps 1 and 2). Pieces left without a slice are not returned."""
    warmup_end = warmup_end_utc(records, params)
    if warmup_end is None:
        return []
    result: list[list[Slice]] = []
    for piece in split_into_pieces(records, params):
        slices = [s for s in piece_slices(piece, params) if s.start_utc >= warmup_end]
        if slices:
            result.append(slices)
    return result


def stretch_speed_mps(slices: Sequence[Slice]) -> float:
    """Mean speed of the slices of a stretch, weighted by duration (total distance over
    total time)."""
    return slice_speed_mps(sum(s.distance_m for s in slices), sum(s.duration_s for s in slices))


def is_stable(speed_mps: float, stretch_mps: float, params: SpeedByHrBandParameters) -> bool:
    """A slice stays in the stretch if its speed is within max_speed_deviation of the
    stretch's mean speed, the bound included (§14, step 3)."""
    return abs(speed_mps - stretch_mps) <= params.max_speed_deviation * stretch_mps


def piece_stretches(slices: Sequence[Slice], params: SpeedByHrBandParameters) -> list[list[Slice]]:
    """All the stretches of one piece, of any duration: the first slice outside the
    stretch's range starts a new one (§14, step 3)."""
    stretches: list[list[Slice]] = []
    for s in slices:
        speed = slice_speed_mps(s.distance_m, s.duration_s)
        if stretches and is_stable(speed, stretch_speed_mps(stretches[-1]), params):
            stretches[-1].append(s)
        else:
            stretches.append([s])
    return stretches


def kept_stretches(
    stretches: Sequence[Sequence[Slice]], params: SpeedByHrBandParameters
) -> list[list[Slice]]:
    """Stretches lasting at least min_stretch_s (first slice included), without their
    first slices (§14, steps 3 and 4)."""
    return [
        list(stretch[params.slices_removed_at_stretch_start :])
        for stretch in stretches
        if sum(s.duration_s for s in stretch) >= params.min_stretch_s
    ]


def run_stretches(records: Sequence[Record], params: SpeedByHrBandParameters) -> list[list[Slice]]:
    """The kept stretches of one run, first slice removed (science.md §14, steps 1 to 4)."""
    return [
        stretch
        for piece in run_slices(records, params)
        for stretch in kept_stretches(piece_stretches(piece, params), params)
    ]
