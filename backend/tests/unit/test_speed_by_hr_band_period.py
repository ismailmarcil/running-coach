"""Unit tests for the speed by heart-rate band over a period, the whole calculation
(science.md §14, steps 0 to 7), on synthetic points. Expected values are computed by hand.

A steady run below: 2.5 m/s and 150 bpm, one point every 4 s from 0 to 1200 s. Its slices
start every 60 s; the warm-up leaves out those starting before 600 s, which leaves 10
slices, one stretch; its first slice is removed: 9 slices, 540 s, in one band.
"""

from datetime import UTC, datetime, timedelta

import pytest

from coach.analytics.science.common.hr_max import HrMaxSource
from coach.analytics.science.common.parameters import SpeedByHrBandParameters
from coach.analytics.science.speed_by_hr_band.bands import BandStatus, HrBand
from coach.analytics.science.speed_by_hr_band.period import (
    PeriodRun,
    ResultStatus,
    select_runs,
    speed_by_hr_band,
)
from coach.domain.models import Record

PARAMS = SpeedByHrBandParameters()
T0 = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)


def steady_run(run_id: int, end_s: int = 1200, heart_rate: int = 150) -> PeriodRun:
    records = tuple(
        Record(
            index=i + 1,
            lap_index=1,
            time_utc=T0 + timedelta(days=run_id, seconds=s),
            timer_segment=1,
            heart_rate=heart_rate,
            speed_mps=None,
            distance_m=2.5 * s,
        )
        for i, s in enumerate(range(0, end_s + 1, 4))
    )
    return PeriodRun(run_id, records)


# --- HRmax of the period (step 0) ---------------------------------------------------------


@pytest.mark.parametrize(
    ("entered", "watch", "expected"),
    [
        (190, 200, (190, HrMaxSource.ENTERED)),
        (None, 200, (200, HrMaxSource.WATCH)),
    ],
)
def test_the_hr_max_is_the_entered_one_else_the_watch_one(
    entered: int | None, watch: int | None, expected: tuple[int, HrMaxSource]
) -> None:
    result = speed_by_hr_band([steady_run(1)], entered, watch, PARAMS)
    assert (result.hr_max_bpm, result.hr_max_source) == expected


def test_one_hr_max_is_applied_to_all_the_runs() -> None:
    # 150 bpm is 100 % of an entered HRmax of 150, whatever the watch says.
    result = speed_by_hr_band([steady_run(1), steady_run(2)], 150, 200, PARAMS)
    assert [b.band for b in result.bands] == [HrBand(95, 100)]


def test_without_hr_max_nothing_is_computed() -> None:
    result = speed_by_hr_band([steady_run(1)], None, None, PARAMS)
    assert result.status == ResultStatus.HR_MAX_UNKNOWN
    assert (result.hr_max_bpm, result.hr_max_source) == (None, None)
    assert (result.runs_count, result.bands) == (0, ())
    assert result.period_runs_count == 1  # the runs looked at are still counted


# --- Statuses -----------------------------------------------------------------------------


def test_a_period_without_run_has_no_steady_stretch() -> None:
    result = speed_by_hr_band([], None, 200, PARAMS)
    assert result.status == ResultStatus.NO_STEADY_STRETCH
    assert (result.runs_count, result.bands) == (0, ())
    assert result.hr_max_bpm == 200  # the HRmax is still given


def test_runs_without_stretch_give_no_steady_stretch() -> None:
    # 9 min: the whole run is in the warm-up.
    result = speed_by_hr_band([steady_run(1, end_s=540)], None, 200, PARAMS)
    assert result.status == ResultStatus.NO_STEADY_STRETCH


def test_one_steady_run_gives_one_band_with_its_counts_only() -> None:
    result = speed_by_hr_band([steady_run(1)], None, 200, PARAMS)
    assert result.status == ResultStatus.OK
    assert result.runs_count == 1
    [band] = result.bands
    assert band.band == HrBand(75, 80)  # 150 / 200 = 75 %
    assert band.status == BandStatus.NOT_ENOUGH_RUNS
    assert band.duration_s == pytest.approx(540)
    assert band.mean_speed_mps is None


def test_six_steady_runs_give_the_mean_of_the_band() -> None:
    result = speed_by_hr_band([steady_run(i) for i in range(1, 7)], None, 200, PARAMS)
    [band] = result.bands
    assert (result.runs_count, band.status) == (6, BandStatus.OK)
    assert band.mean_speed_mps == pytest.approx(2.5)


def test_runs_count_only_counts_runs_with_a_segment() -> None:
    runs = [steady_run(1), steady_run(2, end_s=540)]
    assert speed_by_hr_band(runs, None, 200, PARAMS).runs_count == 1


# --- Selection of the runs ----------------------------------------------------------------


def test_the_selection_keeps_every_run() -> None:
    runs = [steady_run(1), steady_run(2, end_s=540)]
    assert select_runs(runs) == runs


# --- What a result lists ------------------------------------------------------------------


def test_period_runs_count_counts_runs_with_and_without_a_stretch() -> None:
    runs = [steady_run(1), steady_run(2, end_s=540)]
    result = speed_by_hr_band(runs, None, 200, PARAMS)
    assert (result.runs_count, result.period_runs_count) == (1, 2)


def test_period_runs_count_without_any_stretch() -> None:
    result = speed_by_hr_band([steady_run(1, end_s=540)], None, 200, PARAMS)
    assert result.status == ResultStatus.NO_STEADY_STRETCH
    assert (result.runs_count, result.period_runs_count) == (0, 1)


def test_a_period_without_run_has_no_run_looked_at() -> None:
    assert speed_by_hr_band([], None, 200, PARAMS).period_runs_count == 0


def test_the_bands_carry_their_bounds_in_bpm() -> None:
    [band] = speed_by_hr_band([steady_run(1)], None, 206, PARAMS).bands
    # 150 / 206 = 72.8 %: band 70-75 %, 144.2 -> 144 and 154.5 -> 155 bpm.
    assert band.band == HrBand(70, 75)
    assert (band.start_bpm, band.end_bpm) == (144, 155)


def test_a_band_without_stretch_between_two_others_is_listed_empty() -> None:
    # HRmax 200: 140 bpm = 70 %, 170 bpm = 85 %; 75-80 and 80-85 % have nothing.
    runs = [steady_run(1, heart_rate=140), steady_run(2, heart_rate=170)]

    result = speed_by_hr_band(runs, None, 200, PARAMS)

    assert [b.band for b in result.bands] == [
        HrBand(70, 75),
        HrBand(75, 80),
        HrBand(80, 85),
        HrBand(85, 90),
    ]
    assert [b.runs_count for b in result.bands] == [1, 0, 0, 1]
    assert result.runs_count == 2
