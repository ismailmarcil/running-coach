"""EF over a period (science.md §12), the service of the Progress page: database rows ->
analysis of each run (analysis.py) -> trends (science/trends.py) -> read models.

Computed on demand at each call, never stored. This module decides what is shown: which
runs count, and when the overall trend has enough runs to be drawn. The caller provides
the Session and the parameters.
"""

from collections.abc import Collection, Sequence
from datetime import date, timedelta

from sqlalchemy.orm import Session

from coach.analytics.models import EfPoint, EfSeries, TrendLine
from coach.analytics.science.ef import RunAnalysis
from coach.analytics.science.parameters import EfParameters
from coach.analytics.science.trends import change_pct, rolling_mean, theil_sen
from coach.analytics.services.analysis import analyse_stored_run
from coach.db import repositories
from coach.db.tables import ActivityRow


def get_ef_series(
    session: Session,
    date_from: date,
    date_to: date,
    params: EfParameters,
    labels: Collection[str] = (),
    unlabelled: bool = False,
) -> EfSeries:
    """EF of the eligible runs whose local date is in [date_from, date_to], oldest first.

    The 4-week average of the first runs also uses the eligible runs of the 28 days before
    date_from; those runs are neither returned nor counted. The label filter ("or" logic,
    as in /activities) applies to them too: the average only mixes runs of the filter.
    """
    lookback_from = date_from - timedelta(days=params.trend_window_days - 1)
    rows = repositories.list_activities_between(
        session, lookback_from, date_to, with_laps=True, labels=labels, unlabelled=unlabelled
    )
    entered_hr_max = repositories.get_entered_hr_max(session)
    labels_by_id = repositories.labels_by_activity(session, [row.id for row in rows])

    # Eligible = analysable, whatever the reliability. Rows are newest first: reversed.
    eligible: list[tuple[ActivityRow, float, RunAnalysis]] = []
    for row in reversed(rows):
        analysis = analyse_stored_run(row, labels_by_id.get(row.id, []), entered_hr_max, params)
        if analysis.ef is not None:
            eligible.append((row, analysis.ef, analysis))

    means = rolling_mean(
        [(row.local_date, ef) for row, ef, _ in eligible],
        params.trend_window_days,
        params.min_runs_in_window,
    )
    in_period = [
        (row, ef, analysis, mean)
        for (row, ef, analysis), mean in zip(eligible, means, strict=True)
        if row.local_date >= date_from
    ]
    trend_line = _trend_line([(row.local_date, ef) for row, ef, _, _ in in_period], params)
    change = None if trend_line is None else change_pct(trend_line.start_ef, trend_line.end_ef)
    return EfSeries(
        algorithm_version=params.algorithm_version,
        points=[_to_point(row, ef, analysis, mean) for row, ef, analysis, mean in in_period],
        run_count=sum(1 for row in rows if row.local_date >= date_from),
        eligible_count=len(in_period),
        trend_line=trend_line,
        change_pct=change,
        min_runs_for_trend=params.min_runs_for_trend,
        min_trend_span_days=params.min_trend_span_days,
        has_trend=trend_line is not None,
    )


def _trend_line(points: Sequence[tuple[date, float]], params: EfParameters) -> TrendLine | None:
    """Theil-Sen line of the (date, EF) points, from the first to the last run, or None
    with too few runs or too short a span (science.md §12.2).

    x = days since the first run, so the intercept is the line at the first run.
    """
    if len(points) < params.min_runs_for_trend:
        return None
    start_date = min(day for day, _ in points)
    end_date = max(day for day, _ in points)
    span_days = (end_date - start_date).days
    if span_days < params.min_trend_span_days:
        return None
    slope, intercept = theil_sen([((day - start_date).days, ef) for day, ef in points])
    return TrendLine(
        start_date=start_date,
        start_ef=intercept,
        end_date=end_date,
        end_ef=intercept + slope * span_days,
    )


def _to_point(row: ActivityRow, ef: float, analysis: RunAnalysis, mean: float | None) -> EfPoint:
    return EfPoint(
        activity_id=row.id,
        local_date=row.local_date,
        name=row.name or None,  # "" in the Garmin JSON: no name either
        ef=ef,
        decoupling_pct=analysis.decoupling_pct,
        # An eligible run has an EF, hence a known speed above 0: no division by zero.
        avg_pace_s_per_km=1000 / analysis.avg_speed_mps,
        avg_hr=analysis.avg_hr,
        portion_distance_m=analysis.portion.distance_m,
        portion_duration_s=analysis.portion.duration_s,
        reliability=analysis.reliability,
        trend_ef=mean,
    )
