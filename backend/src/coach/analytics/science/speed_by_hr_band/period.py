"""Speed by heart-rate band over a period, the whole calculation (science.md §14, steps 0
to 7): HRmax of the period, selection of the runs, stretches of each run, profile per band.
Pure: no database, no configuration.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from coach.analytics.science.common.hr_max import HrMaxSource, choose_hr_max, hr_max_source
from coach.analytics.science.common.parameters import SpeedByHrBandParameters
from coach.analytics.science.speed_by_hr_band.bands import (
    BandProfile,
    band_profiles,
    fill_band_gaps,
)
from coach.analytics.science.speed_by_hr_band.stretches import run_stretches
from coach.domain.models import Record


class ResultStatus(StrEnum):
    OK = "ok"
    HR_MAX_UNKNOWN = "hr_max_unknown"  # no calculation
    NO_STEADY_STRETCH = "no_steady_stretch"  # no run, or no stretch, in the period


@dataclass(frozen=True)
class PeriodRun:
    """A run of the period, with what the calculation needs."""

    run_id: int
    records: tuple[Record, ...]  # in time order, as stored


@dataclass(frozen=True)
class SpeedByHrBand:
    """The profile of a period. bands is empty unless the status is OK."""

    status: ResultStatus
    hr_max_bpm: int | None
    hr_max_source: HrMaxSource | None
    runs_count: int  # runs with at least one segment
    # Runs of the period after select_runs, with or without a stretch; given whatever the
    # status, so that a client can say how many runs were looked at.
    period_runs_count: int
    # The bands from the lowest to the highest that has a segment, by increasing HR; a
    # band in between without any segment is listed empty (fill_band_gaps).
    bands: tuple[BandProfile, ...]


def select_runs(runs: Sequence[PeriodRun]) -> list[PeriodRun]:
    """The runs that count (§14, step 0): all of them in this version.

    The place of a future rule, such as leaving out treadmill runs (§14, Limits).
    """
    return list(runs)


def speed_by_hr_band(
    runs: Sequence[PeriodRun],
    entered_hr_max_bpm: int | None,
    latest_watch_hr_max_bpm: int | None,
    params: SpeedByHrBandParameters,
) -> SpeedByHrBand:
    """The profile per band of the runs of a period, with one HRmax for all of them: the
    one entered, else the most recent one set in the watch (§14, step 0)."""
    hr_max = choose_hr_max(entered_hr_max_bpm, latest_watch_hr_max_bpm)
    source = hr_max_source(entered_hr_max_bpm, latest_watch_hr_max_bpm)
    selected = select_runs(runs)
    if hr_max is None:
        return SpeedByHrBand(ResultStatus.HR_MAX_UNKNOWN, None, None, 0, len(selected), ())
    stretches = [
        (run.run_id, stretch) for run in selected for stretch in run_stretches(run.records, params)
    ]
    bands = fill_band_gaps(band_profiles(stretches, hr_max, params), hr_max, params)
    return SpeedByHrBand(
        status=ResultStatus.OK if bands else ResultStatus.NO_STEADY_STRETCH,
        hr_max_bpm=hr_max,
        hr_max_source=source,
        runs_count=len({s.run_id for band in bands for s in band.segments}),
        period_runs_count=len(selected),
        bands=tuple(bands),
    )
