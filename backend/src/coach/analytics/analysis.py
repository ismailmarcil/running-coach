"""EF and decoupling (F9): database rows -> pure analysis (ef.py) -> read models.

Computed on demand at each call, never stored: a new HR max, label or parameter applies
at once to the whole history. Shared by the API and, later, the coach. The caller
provides the Session and the parameters.
"""

from collections.abc import Sequence
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from coach.analytics.ef import (
    Portion,
    RunAnalysis,
    RunLabel,
    analyse_run,
    choose_hr_max,
    rolling_mean_ef,
    segments_from_laps,
)
from coach.analytics.models import ActivityAnalysis, AnalysisPortion, EfPoint, EfSeries
from coach.analytics.parameters import EfParameters
from coach.db import repositories
from coach.db.tables import ActivityRow, LabelRow, LapRow
from coach.domain.models import LabelFamily, Lap


def get_activity_analysis(
    session: Session, activity_id: int, params: EfParameters
) -> ActivityAnalysis | None:
    """EF and decoupling of one run, or None if the id is unknown."""
    row = repositories.get_activity(session, activity_id)
    if row is None:
        return None
    entered_hr_max = repositories.get_entered_hr_max(session)
    labels = repositories.labels_by_activity(session, [row.id]).get(row.id, [])
    return _to_activity_analysis(row, _analyse(row, labels, entered_hr_max, params))


def get_ef_series(
    session: Session, date_from: date, date_to: date, params: EfParameters
) -> EfSeries:
    """EF of the eligible runs whose local date is in [date_from, date_to], oldest first.

    The rolling mean of the first days also uses the eligible runs of the trend window
    before date_from; those runs are neither returned nor counted.
    """
    lookback_from = date_from - timedelta(days=params.trend_window_days - 1)
    rows = repositories.list_activities_between(session, lookback_from, date_to, with_laps=True)
    entered_hr_max = repositories.get_entered_hr_max(session)
    labels_by_id = repositories.labels_by_activity(session, [row.id for row in rows])

    # Eligible = analysable, whatever the reliability. Rows are newest first: reversed.
    eligible: list[tuple[ActivityRow, float, RunAnalysis]] = []
    for row in reversed(rows):
        analysis = _analyse(row, labels_by_id.get(row.id, []), entered_hr_max, params)
        if analysis.ef is not None:
            eligible.append((row, analysis.ef, analysis))

    trend = rolling_mean_ef(
        [(row.local_date, ef) for row, ef, _ in eligible], params.trend_window_days
    )
    in_period = [
        (row, ef, analysis, mean)
        for (row, ef, analysis), mean in zip(eligible, trend, strict=True)
        if row.local_date >= date_from
    ]
    has_trend = len(in_period) >= params.min_runs_for_trend
    return EfSeries(
        algorithm_version=params.algorithm_version,
        points=[
            EfPoint(
                activity_id=row.id,
                local_date=row.local_date,
                ef=ef,
                reliability=analysis.reliability,
                trend_ef=mean if has_trend else None,
            )
            for row, ef, analysis, mean in in_period
        ],
        eligible_count=len(in_period),
        min_runs_for_trend=params.min_runs_for_trend,
        has_trend=has_trend,
    )


def _analyse(
    row: ActivityRow,
    labels: Sequence[LabelRow],
    entered_hr_max: int | None,
    params: EfParameters,
) -> RunAnalysis:
    """Run ef-1 on one stored run, with its labels (F10).

    HR max: the entered one, else the watch value of this run.
    """
    segments = segments_from_laps([_to_lap(lap) for lap in row.laps])
    hr_max = choose_hr_max(entered_hr_max, row.watch_hr_max)
    run_labels = frozenset(
        RunLabel(code=label.code, family=LabelFamily(label.family)) for label in labels
    )
    return analyse_run(segments, hr_max, row.sub_sport, params, labels=run_labels)


def _to_lap(row: LapRow) -> Lap:
    """Stored lap -> domain lap, the input of segments_from_laps."""
    return Lap(
        index=row.lap_index,
        start_time_utc=row.start_time_utc,
        end_time_utc=row.end_time_utc,
        distance_m=row.distance_m,
        timer_time_s=row.timer_time_s,
        elapsed_time_s=row.elapsed_time_s,
        avg_speed_mps=row.avg_speed_mps,
        avg_hr=row.avg_hr,
        max_hr=row.max_hr,
        trigger=row.trigger,
        ascent_m=row.ascent_m,
        descent_m=row.descent_m,
    )


def _to_activity_analysis(row: ActivityRow, analysis: RunAnalysis) -> ActivityAnalysis:
    return ActivityAnalysis(
        activity_id=row.id,
        algorithm_version=analysis.algorithm_version,
        analysable=analysis.analysable,
        reasons=list(analysis.reasons),
        portion=None if analysis.portion is None else _to_portion(analysis.portion, row),
        ef=analysis.ef,
        decoupling_pct=analysis.decoupling_pct,
        decoupling_verdict=analysis.decoupling_verdict,
        flags=list(analysis.flags),
        reliability=analysis.reliability,
    )


def _to_portion(portion: Portion, row: ActivityRow) -> AnalysisPortion:
    # Same offset for the whole run: a run never changes timezone in V1.
    utc_offset = row.start_time_local - row.start_time_utc.replace(tzinfo=None)
    return AnalysisPortion(
        first_lap=portion.first_lap,
        last_lap=portion.last_lap,
        lap_count=portion.lap_count,
        start_time_local=_to_local(portion.start_utc, utc_offset),
        end_time_local=_to_local(portion.end_utc, utc_offset),
        duration_s=portion.duration_s,
    )


def _to_local(instant_utc: datetime, utc_offset: timedelta) -> datetime:
    """Aware UTC instant -> naive local wall-clock time."""
    return instant_utc.replace(tzinfo=None) + utc_offset
