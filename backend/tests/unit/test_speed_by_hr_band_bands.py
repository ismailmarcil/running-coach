"""Unit tests for the speed by heart-rate band, from stretches to the profile per band
(science.md §14, steps 5 to 7). Expected values are computed by hand."""

from datetime import UTC, datetime, timedelta

import pytest

from coach.analytics.science.common.parameters import SpeedByHrBandParameters
from coach.analytics.science.speed_by_hr_band.bands import (
    BandProfile,
    BandStatus,
    HrBand,
    Segment,
    all_bands,
    band_bounds_bpm,
    band_of,
    band_profile,
    band_profiles,
    fill_band_gaps,
    mean_speed_mps,
    stretch_segments,
    weighted_quantile_speed_mps,
)
from coach.analytics.science.speed_by_hr_band.stretches import Slice

PARAMS = SpeedByHrBandParameters()
HR_MAX = 200
T0 = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)


def slice_at(start_s: float, hr_bpm: float, speed_mps: float = 2.5) -> Slice:
    return Slice(T0 + timedelta(seconds=start_s), 60.0, speed_mps * 60, hr_bpm)


def segment(speed_mps: float, duration_s: float, run_id: int = 1) -> Segment:
    return Segment(run_id, 80.0, speed_mps * duration_s, duration_s)


# --- Bands -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("pct", "band"),
    [
        (49.9, HrBand(None, 50)),
        (50.0, HrBand(50, 55)),
        (54.99, HrBand(50, 55)),
        (55.0, HrBand(55, 60)),  # the lower bound is in the band, the upper is not
        (99.9, HrBand(95, 100)),
        (100.0, HrBand(95, 100)),  # except 100 % exactly
        (100.1, HrBand(100, None)),
    ],
)
def test_the_band_of_a_heart_rate(pct: float, band: HrBand) -> None:
    assert band_of(pct, PARAMS) == band


def test_a_stretch_spanning_two_bands_is_split_slice_by_slice() -> None:
    # HRmax 200: 158 bpm = 79 %, 162 bpm = 81 %. The two slices at 79 % are not
    # consecutive but make one segment.
    stretch = [slice_at(0, 158), slice_at(60, 162, speed_mps=3.0), slice_at(120, 158)]

    segments = stretch_segments(7, stretch, HR_MAX, PARAMS)

    assert segments == {
        HrBand(75, 80): Segment(7, 79.0, 300.0, 120.0),
        HrBand(80, 85): Segment(7, 81.0, 180.0, 60.0),
    }


def test_the_heart_rate_of_a_segment_is_weighted_by_duration() -> None:
    # 156 bpm for 60 s and 159 bpm for 120 s: (156 * 60 + 159 * 120) / 180 = 158 = 79 %.
    longer = Slice(T0 + timedelta(seconds=60), 120.0, 300.0, 159)

    [only] = stretch_segments(1, [slice_at(0, 156), longer], HR_MAX, PARAMS).values()

    assert only.hr_pct == pytest.approx(79.0)


# --- Mean and quartiles ----------------------------------------------------------------

# Speeds and durations: 2.0 m/s 60 s, 2.5 m/s 120 s, 3.0 m/s 60 s, 3.5 m/s 60 s.
# Total 300 s; cumulative durations by speed: 60, 180, 240, 300.
HAND = [segment(3.0, 60), segment(2.0, 60), segment(3.5, 60), segment(2.5, 120)]


def test_the_mean_speed_is_the_total_distance_over_the_total_time() -> None:
    # (120 + 300 + 180 + 210) / 300 = 2.7 (the simple mean would be 2.75).
    assert mean_speed_mps(HAND) == pytest.approx(2.7)


def test_the_quartiles_are_weighted_by_duration() -> None:
    # First quartile: 75 s are reached in the 2.5 m/s segment (60 < 75 <= 180).
    # Third quartile: 225 s are reached in the 3.0 m/s segment (180 < 225 <= 240).
    assert weighted_quantile_speed_mps(HAND, 0.25) == 2.5
    assert weighted_quantile_speed_mps(HAND, 0.75) == 3.0


def test_a_quartile_falling_exactly_on_a_boundary_takes_that_segment() -> None:
    # Four segments of 60 s: 25 % of 240 s = 60 s, reached at the end of the first one.
    segments = [segment(v, 60) for v in (2.0, 2.5, 3.0, 3.5)]

    assert weighted_quantile_speed_mps(segments, 0.25) == 2.0
    assert weighted_quantile_speed_mps(segments, 0.75) == 3.0


# --- Minimum of runs -------------------------------------------------------------------


def test_below_6_runs_a_band_has_counts_and_segments_but_no_mean() -> None:
    segments = [segment(2.5, 60, run_id=r) for r in range(5)] + [segment(2.5, 60, run_id=0)]

    profile = band_profile(HrBand(80, 85), segments, HR_MAX, PARAMS)

    assert profile.status == BandStatus.NOT_ENOUGH_RUNS
    assert profile.runs_count == 5  # runs, not segments
    assert profile.duration_s == 360.0
    assert profile.mean_speed_mps is None
    assert profile.slow_quartile_speed_mps is None
    assert profile.fast_quartile_speed_mps is None
    assert profile.segments == tuple(segments)


def test_with_6_runs_a_band_has_its_mean_and_quartiles() -> None:
    segments = [segment(2.0 + r / 10, 60, run_id=r) for r in range(6)]  # 2.0 ... 2.5

    profile = band_profile(HrBand(80, 85), segments, HR_MAX, PARAMS)

    assert profile.status == BandStatus.OK
    assert profile.mean_speed_mps == pytest.approx(2.25)
    assert profile.slow_quartile_speed_mps == pytest.approx(2.1)  # 90 s in the 2nd
    assert profile.fast_quartile_speed_mps == pytest.approx(2.4)  # 270 s in the 5th


# --- Profile ---------------------------------------------------------------------------


def test_bands_come_by_increasing_heart_rate_open_bands_included() -> None:
    # HRmax 200: 210 bpm = 105 %, 90 bpm = 45 %, 170 bpm = 85 %.
    stretches = [(1, [slice_at(0, 210)]), (2, [slice_at(0, 90)]), (3, [slice_at(0, 170)])]

    profiles = band_profiles(stretches, HR_MAX, PARAMS)

    assert [p.band for p in profiles] == [HrBand(None, 50), HrBand(85, 90), HrBand(100, None)]
    assert all(p.status == BandStatus.NOT_ENOUGH_RUNS for p in profiles)


def test_segments_of_several_stretches_of_one_run_count_as_one_run() -> None:
    stretches = [(1, [slice_at(0, 170)]), (1, [slice_at(600, 170)])]

    [profile] = band_profiles(stretches, HR_MAX, PARAMS)

    assert profile.runs_count == 1
    assert len(profile.segments) == 2
    assert profile.duration_s == 120.0


# --- Bounds in bpm ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("pct", "bpm"),
    [
        (70, 144),  # 144.2
        (75, 155),  # 154.5: half up (round() would give 154)
        (80, 165),  # 164.8
        (85, 175),  # 175.1
        (90, 185),  # 185.4
        (95, 196),  # 195.7
        (100, 206),
    ],
)
def test_a_bound_in_bpm_is_rounded_to_the_nearest_half_up(pct: int, bpm: int) -> None:
    assert band_bounds_bpm(HrBand(pct, pct + 5), 206)[0] == bpm


def test_a_closed_band_has_both_bounds_in_bpm() -> None:
    assert band_bounds_bpm(HrBand(75, 80), 206) == (155, 165)


def test_an_open_end_has_no_bound_in_bpm() -> None:
    assert band_bounds_bpm(HrBand(None, 50), 206) == (None, 103)
    assert band_bounds_bpm(HrBand(100, None), 206) == (206, None)


def test_a_profile_carries_the_bounds_in_bpm() -> None:
    profile = band_profile(HrBand(75, 80), [segment(2.5, 60)], 206, PARAMS)
    assert (profile.start_bpm, profile.end_bpm) == (155, 165)


# --- Every band, gaps filled -----------------------------------------------------------


def test_all_bands_go_from_the_open_band_below_to_the_open_band_above() -> None:
    bands = all_bands(PARAMS)
    assert bands[0] == HrBand(None, 50)
    assert bands[1:3] == [HrBand(50, 55), HrBand(55, 60)]
    assert bands[-2:] == [HrBand(95, 100), HrBand(100, None)]
    assert len(bands) == 12  # 10 bands of 5 points, plus the two open ones


def profile_of(band: HrBand, run_ids: range) -> BandProfile:
    return band_profile(band, [segment(2.5, 60, run_id=r) for r in run_ids], HR_MAX, PARAMS)


def test_a_band_without_segment_between_two_others_is_added_empty() -> None:
    low = profile_of(HrBand(70, 75), range(6))
    high = profile_of(HrBand(85, 90), range(2))

    filled = fill_band_gaps([low, high], HR_MAX, PARAMS)

    assert [p.band for p in filled] == [
        HrBand(70, 75),
        HrBand(75, 80),
        HrBand(80, 85),
        HrBand(85, 90),
    ]
    assert (filled[0], filled[-1]) == (low, high)  # the computed ones are kept as they are
    for empty in filled[1:3]:
        assert empty.status == BandStatus.NOT_ENOUGH_RUNS
        assert (empty.runs_count, empty.duration_s, empty.segments) == (0, 0, ())
        assert empty.mean_speed_mps is None
        assert empty.slow_quartile_speed_mps is None
        assert empty.fast_quartile_speed_mps is None
    assert (filled[1].start_bpm, filled[1].end_bpm) == (150, 160)  # HRmax 200


def test_no_band_is_added_before_the_lowest_nor_after_the_highest() -> None:
    profiles = [profile_of(HrBand(75, 80), range(1)), profile_of(HrBand(80, 85), range(1))]
    assert fill_band_gaps(profiles, HR_MAX, PARAMS) == profiles


def test_a_single_band_stays_alone() -> None:
    profiles = [profile_of(HrBand(85, 90), range(3))]
    assert fill_band_gaps(profiles, HR_MAX, PARAMS) == profiles


def test_open_bands_are_filled_like_the_others() -> None:
    # Below 50 % and 55-60 %: the gap 50-55 % is filled.
    profiles = [profile_of(HrBand(None, 50), range(1)), profile_of(HrBand(55, 60), range(1))]

    filled = fill_band_gaps(profiles, HR_MAX, PARAMS)

    assert [p.band for p in filled] == [HrBand(None, 50), HrBand(50, 55), HrBand(55, 60)]


def test_no_band_gives_no_band() -> None:
    assert fill_band_gaps([], HR_MAX, PARAMS) == []
