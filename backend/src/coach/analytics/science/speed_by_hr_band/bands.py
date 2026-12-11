"""Speed by heart-rate band, from the stretches to the profile per band (science.md §14,
steps 5 to 7). Pure: no database, no configuration.

Each calculation (band of a heart rate, mean, quartile) is its own function, so that it
can be replaced without touching the rest.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from coach.analytics.science.common.parameters import SpeedByHrBandParameters
from coach.analytics.science.speed_by_hr_band.stretches import Slice, slice_speed_mps


class BandStatus(StrEnum):
    OK = "ok"
    NOT_ENOUGH_RUNS = "not_enough_runs"  # counts only: no mean, no quartiles


@dataclass(frozen=True)
class HrBand:
    """A band in points of % of HRmax: [start, end), the highest closed at its end.

    start is None for the open band below the lowest bound, end is None for the open
    band above the highest bound.
    """

    start_pct: int | None
    end_pct: int | None


@dataclass(frozen=True)
class Segment:
    """The slices of one stretch that fall in one band (§14, step 6)."""

    run_id: int
    hr_pct: float  # mean heart rate in % of HRmax, weighted by duration
    distance_m: float
    duration_s: float

    @property
    def speed_mps(self) -> float:
        return slice_speed_mps(self.distance_m, self.duration_s)


@dataclass(frozen=True)
class BandProfile:
    """The result for one band. Mean and quartiles only with status OK."""

    band: HrBand
    status: BandStatus
    runs_count: int
    duration_s: float
    mean_speed_mps: float | None
    slow_quartile_speed_mps: float | None  # first quartile of the speeds
    fast_quartile_speed_mps: float | None  # third quartile of the speeds
    segments: tuple[Segment, ...]


def hr_pct(hr_bpm: float, hr_max_bpm: int) -> float:
    return 100 * hr_bpm / hr_max_bpm


def band_of(pct: float, params: SpeedByHrBandParameters) -> HrBand:
    """Band of a heart rate in % of HRmax (§14, step 5): the lower bound is in the band,
    the upper bound is not, except the highest bound itself; plus two open bands."""
    width, lowest, highest = params.band_width_pct, params.lowest_band_pct, params.highest_band_pct
    if pct < lowest:
        return HrBand(None, lowest)
    if pct > highest:
        return HrBand(highest, None)
    if pct == highest:
        return HrBand(highest - width, highest)
    start = math.floor(pct / width) * width
    return HrBand(start, start + width)


def stretch_segments(
    run_id: int, stretch: Sequence[Slice], hr_max_bpm: int, params: SpeedByHrBandParameters
) -> dict[HrBand, Segment]:
    """Each slice goes into the band of its own heart rate; the slices of the stretch in
    one band, consecutive or not, make one segment."""
    by_band: dict[HrBand, list[Slice]] = {}
    for s in stretch:
        by_band.setdefault(band_of(hr_pct(s.mean_hr_bpm, hr_max_bpm), params), []).append(s)
    return {band: make_segment(run_id, slices, hr_max_bpm) for band, slices in by_band.items()}


def make_segment(run_id: int, slices: Sequence[Slice], hr_max_bpm: int) -> Segment:
    duration_s = sum(s.duration_s for s in slices)
    mean_hr = sum(s.mean_hr_bpm * s.duration_s for s in slices) / duration_s
    return Segment(
        run_id=run_id,
        hr_pct=hr_pct(mean_hr, hr_max_bpm),
        distance_m=sum(s.distance_m for s in slices),
        duration_s=duration_s,
    )


def mean_speed_mps(segments: Sequence[Segment]) -> float:
    """Mean speed weighted by duration: total distance over total time."""
    return slice_speed_mps(sum(s.distance_m for s in segments), sum(s.duration_s for s in segments))


def weighted_quantile_speed_mps(segments: Sequence[Segment], q: float) -> float:
    """Speed of the first segment, sorted by speed, at which the cumulative duration
    reaches q x the total duration (no interpolation)."""
    ordered = sorted(segments, key=lambda s: s.speed_mps)
    target = q * sum(s.duration_s for s in ordered)
    cumulative = 0.0
    for segment in ordered:
        cumulative += segment.duration_s
        if cumulative >= target:
            return segment.speed_mps
    return ordered[-1].speed_mps  # only reached through rounding of the sums


def band_profile(
    band: HrBand, segments: Sequence[Segment], params: SpeedByHrBandParameters
) -> BandProfile:
    """Counts of one band, and its mean and quartiles if it has enough runs (§14, 6-7)."""
    runs_count = len({s.run_id for s in segments})
    enough = runs_count >= params.min_runs_per_band
    return BandProfile(
        band=band,
        status=BandStatus.OK if enough else BandStatus.NOT_ENOUGH_RUNS,
        runs_count=runs_count,
        duration_s=sum(s.duration_s for s in segments),
        mean_speed_mps=mean_speed_mps(segments) if enough else None,
        slow_quartile_speed_mps=weighted_quantile_speed_mps(segments, 0.25) if enough else None,
        fast_quartile_speed_mps=weighted_quantile_speed_mps(segments, 0.75) if enough else None,
        segments=tuple(segments),
    )


def band_profiles(
    stretches: Sequence[tuple[int, Sequence[Slice]]],
    hr_max_bpm: int,
    params: SpeedByHrBandParameters,
) -> list[BandProfile]:
    """One profile per band that has at least one segment, by increasing heart rate.

    stretches: (run id, stretch) pairs, the stretches of all the runs of the period.
    """
    by_band: dict[HrBand, list[Segment]] = {}
    for run_id, stretch in stretches:
        for band, segment in stretch_segments(run_id, stretch, hr_max_bpm, params).items():
            by_band.setdefault(band, []).append(segment)
    return [
        band_profile(band, segments, params)
        for band, segments in sorted(by_band.items(), key=lambda item: _band_order(item[0]))
    ]


def _band_order(band: HrBand) -> float:
    return -math.inf if band.start_pct is None else band.start_pct
