"""Speed by heart-rate band over a period (science.md §14), the service: database rows ->
pure calculation (science/speed_by_hr_band/) -> API model.

Computed on demand at each call, never stored. No formula here: this module reads the
database, hands the points to the calculation, and adds what the calculation does not
know (algorithm version, period, local dates, paces). The caller provides the Session and
the parameters.
"""

from collections.abc import Collection
from datetime import date

from sqlalchemy.orm import Session

from coach.analytics.models import (
    SpeedByHrBandProfile,
    SpeedByHrBandResult,
    SpeedByHrBandSegment,
)
from coach.analytics.science.common.pace import pace_s_per_km
from coach.analytics.science.common.parameters import SpeedByHrBandParameters
from coach.analytics.science.speed_by_hr_band.bands import BandProfile, Segment
from coach.analytics.science.speed_by_hr_band.period import PeriodRun, speed_by_hr_band
from coach.db import repositories
from coach.db.tables import RecordRow
from coach.domain.models import Record


def get_speed_by_hr_band(
    session: Session,
    date_from: date,
    date_to: date,
    params: SpeedByHrBandParameters,
    labels: Collection[str] = (),
    unlabelled: bool = False,
) -> SpeedByHrBandResult:
    """Pace per HR band of the runs whose local date is in [date_from, date_to].

    Same label filter as the EF series ("or" logic, as in /activities): without one, every
    run of the period counts. One HR max for the whole period: the one entered, else the
    most recent one set in the watch (chosen by the calculation).
    """
    rows = repositories.list_activities_between(
        session, date_from, date_to, labels=labels, unlabelled=unlabelled
    )
    rows.reverse()  # newest first -> oldest first: the order of the segments in each band
    points = repositories.records_by_activity(session, [row.id for row in rows])
    runs = [
        PeriodRun(run_id=row.id, records=tuple(_to_record(point) for point in points[row.id]))
        for row in rows
    ]
    latest_watch = repositories.latest_watch_hr_max(session)
    result = speed_by_hr_band(
        runs,
        entered_hr_max_bpm=repositories.get_entered_hr_max(session),
        latest_watch_hr_max_bpm=None if latest_watch is None else latest_watch[0],
        params=params,
    )
    local_dates = {row.id: row.local_date for row in rows}
    return SpeedByHrBandResult(
        status=result.status,
        algorithm_version=params.algorithm_version,
        hr_max_bpm=result.hr_max_bpm,
        hr_max_source=result.hr_max_source,
        period_from=date_from,
        period_to=date_to,
        runs_count=result.runs_count,
        period_runs_count=result.period_runs_count,
        min_runs_per_band=params.min_runs_per_band,
        bands=[_to_profile(band, local_dates) for band in result.bands],
    )


def _to_record(row: RecordRow) -> Record:
    """A stored point back into the domain point the calculation reads."""
    return Record(
        index=row.record_index,
        lap_index=row.lap_index,
        time_utc=row.time_utc,
        timer_segment=row.timer_segment,
        heart_rate=row.heart_rate,
        speed_mps=row.speed_mps,
        distance_m=row.distance_m,
    )


def _to_profile(band: BandProfile, local_dates: dict[int, date]) -> SpeedByHrBandProfile:
    return SpeedByHrBandProfile(
        band_start_pct=band.band.start_pct,
        band_end_pct=band.band.end_pct,
        band_start_bpm=band.start_bpm,
        band_end_bpm=band.end_bpm,
        status=band.status,
        runs_count=band.runs_count,
        duration_s=band.duration_s,
        mean_pace_s_per_km=_pace_of_speed(band.mean_speed_mps),
        slow_quartile_pace_s_per_km=_pace_of_speed(band.slow_quartile_speed_mps),
        fast_quartile_pace_s_per_km=_pace_of_speed(band.fast_quartile_speed_mps),
        segments=[_to_segment(segment, local_dates) for segment in band.segments],
    )


def _to_segment(segment: Segment, local_dates: dict[int, date]) -> SpeedByHrBandSegment:
    return SpeedByHrBandSegment(
        activity_id=segment.run_id,
        local_date=local_dates[segment.run_id],
        hr_pct=segment.hr_pct,
        distance_m=segment.distance_m,
        duration_s=segment.duration_s,
        pace_s_per_km=pace_s_per_km(segment.distance_m, segment.duration_s),
    )


def _pace_of_speed(speed_mps: float | None) -> float | None:
    """The pace of a speed through the one pace function: a speed is the distance covered
    in 1 s. None stays None (a band without enough runs has no mean nor quartiles)."""
    return None if speed_mps is None else pace_s_per_km(speed_mps, 1.0)
