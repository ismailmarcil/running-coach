"""EF over a period (science.md §9), the service of the Progress page: database rows ->
analysis of each run (analysis.py) -> trends (science/common/trends.py) -> results.

compute_ef_period does every calculation once and returns an internal result (EfPeriod,
frozen dataclasses). Two readers turn it into their own contract: get_ef_series below
(the API model EfSeries) and the coach (aero/context.py). Computed on demand at each call,
never stored. This module decides what is shown: which runs count, and when the overall
trend has enough runs to be drawn. The caller provides the Session and the parameters.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from sqlalchemy.orm import Session

from coach.analytics.models import EfPoint, EfSeries, TrendLine
from coach.analytics.science.common.parameters import EfParameters
from coach.analytics.science.common.trends import (
    TrendVerdict,
    change_pct,
    line_change_pct,
    rolling_mean,
    sen_slope_interval,
    theil_sen,
    trend_verdict,
)
from coach.analytics.science.ef.ef import (
    EligibleRun,
    Flag,
    Reason,
    aerobic_ceiling,
    choose_hr_max,
    eligible_run,
    hr_above_ceiling_bpm,
)
from coach.analytics.services.analysis import analyse_stored_run
from coach.db import repositories
from coach.db.tables import ActivityRow


class HrMaxSource(StrEnum):
    ENTERED = "entered"  # coach profile --hr-max
    WATCH = "watch"  # set in the watch, read from the FIT file


@dataclass(frozen=True)
class EfPeriodRun:
    """One eligible run of the period, with everything the readers may show."""

    activity_id: int
    local_date: date
    name: str | None
    labels: tuple[str, ...]  # label codes, in display order
    run: EligibleRun  # EF, decoupling, pace and HR of the portion, portion, reliability
    flags: tuple[Flag, ...]
    # Portion HR minus this run's aerobic ceiling (negative: below it); None without HR max.
    hr_above_ceiling_bpm: float | None
    # 4-week average at this run's date; None with fewer than 3 runs in the window.
    avg_4w: float | None
    ef_vs_avg_4w_pct: float | None  # EF of the run vs avg_4w, in % of avg_4w


@dataclass(frozen=True)
class EfPeriodExcluded:
    """A run of the period without EF (not analysable), with the first of its reasons."""

    activity_id: int
    local_date: date
    name: str | None
    labels: tuple[str, ...]
    distance_m: float
    reason: Reason


@dataclass(frozen=True)
class EfPeriodTrend:
    """Theil-Sen line over the period, its change and the confidence interval (§9)."""

    start_date: date
    start_ef: float  # the line at the first run, not the run itself
    end_date: date
    end_ef: float
    change_pct: float
    change_ci_low_pct: float  # bounds of the 95 % interval, as a change over the period
    change_ci_high_pct: float
    verdict: TrendVerdict


@dataclass(frozen=True)
class EfPeriod:
    """Everything computed on the EF of a period, before it is shaped for a reader."""

    algorithm_version: str
    runs: tuple[EfPeriodRun, ...]  # eligible runs of the period, oldest first
    excluded: tuple[EfPeriodExcluded, ...]  # runs of the period without EF, oldest first
    run_count: int  # runs of the period, eligible or not, after the label filter
    trend: EfPeriodTrend | None  # None with too few runs or too short a span
    # HR max as the profile shows it: the entered one, else the most recent watch value.
    # Each run is still analysed with its own (entered, else its watch value).
    hr_max_bpm: int | None
    hr_max_source: HrMaxSource | None
    aerobic_ceiling_bpm: float | None


def compute_ef_period(
    session: Session,
    date_from: date,
    date_to: date,
    params: EfParameters,
    labels: Collection[str] = (),
    unlabelled: bool = False,
) -> EfPeriod:
    """EF of the runs whose local date is in [date_from, date_to], with the trends.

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

    # Rows are newest first: reversed. Eligible = analysable, whatever the reliability.
    eligible: list[tuple[ActivityRow, EligibleRun, tuple[Flag, ...], tuple[str, ...]]] = []
    excluded: list[EfPeriodExcluded] = []
    for row in reversed(rows):
        run_labels = labels_by_id.get(row.id, [])
        codes = tuple(label.code for label in run_labels)
        analysis = analyse_stored_run(row, run_labels, entered_hr_max, params)
        if analysis.ef is not None:
            eligible.append((row, eligible_run(analysis), analysis.flags, codes))
        elif row.local_date >= date_from:
            excluded.append(
                EfPeriodExcluded(
                    activity_id=row.id,
                    local_date=row.local_date,
                    name=row.name or None,  # "" in the Garmin JSON: no name either
                    labels=codes,
                    distance_m=row.distance_m,
                    reason=analysis.reasons[0],
                )
            )

    means = rolling_mean(
        [(row.local_date, run.ef) for row, run, _, _ in eligible],
        params.trend_window_days,
        params.min_runs_in_window,
    )
    runs = tuple(
        _to_period_run(row, run, flags, codes, mean, entered_hr_max, params)
        for (row, run, flags, codes), mean in zip(eligible, means, strict=True)
        if row.local_date >= date_from
    )
    hr_max_bpm, hr_max_source = _profile_hr_max(session, entered_hr_max)
    return EfPeriod(
        algorithm_version=params.algorithm_version,
        runs=runs,
        excluded=tuple(excluded),
        run_count=sum(1 for row in rows if row.local_date >= date_from),
        trend=_trend([(run.local_date, run.run.ef) for run in runs], params),
        hr_max_bpm=hr_max_bpm,
        hr_max_source=hr_max_source,
        aerobic_ceiling_bpm=aerobic_ceiling(hr_max_bpm, params),
    )


def get_ef_series(
    session: Session,
    date_from: date,
    date_to: date,
    params: EfParameters,
    labels: Collection[str] = (),
    unlabelled: bool = False,
) -> EfSeries:
    """EF of the eligible runs of the period, oldest first: the response of /analysis/ef.

    See compute_ef_period for the period, the lookback and the label filter.
    """
    period = compute_ef_period(session, date_from, date_to, params, labels, unlabelled)
    trend = period.trend
    return EfSeries(
        algorithm_version=period.algorithm_version,
        points=[_to_point(run) for run in period.runs],
        run_count=period.run_count,
        eligible_count=len(period.runs),
        trend_line=None
        if trend is None
        else TrendLine(
            start_date=trend.start_date,
            start_ef=trend.start_ef,
            end_date=trend.end_date,
            end_ef=trend.end_ef,
        ),
        change_pct=None if trend is None else trend.change_pct,
        min_runs_for_trend=params.min_runs_for_trend,
        min_trend_span_days=params.min_trend_span_days,
        has_trend=trend is not None,
    )


def _to_period_run(
    row: ActivityRow,
    run: EligibleRun,
    flags: tuple[Flag, ...],
    labels: tuple[str, ...],
    mean: float | None,
    entered_hr_max: int | None,
    params: EfParameters,
) -> EfPeriodRun:
    # Same HR max as the analysis of this run: entered, else its own watch value.
    ceiling = aerobic_ceiling(choose_hr_max(entered_hr_max, row.watch_hr_max), params)
    return EfPeriodRun(
        activity_id=row.id,
        local_date=row.local_date,
        name=row.name or None,
        labels=labels,
        run=run,
        flags=flags,
        hr_above_ceiling_bpm=hr_above_ceiling_bpm(run.avg_hr, ceiling),
        avg_4w=mean,
        ef_vs_avg_4w_pct=None if mean is None else change_pct(mean, run.ef),
    )


def _profile_hr_max(
    session: Session, entered_hr_max: int | None
) -> tuple[int | None, HrMaxSource | None]:
    """The entered HR max, else the most recent watch value, with its source."""
    if entered_hr_max is not None:
        return entered_hr_max, HrMaxSource.ENTERED
    latest_watch = repositories.latest_watch_hr_max(session)
    if latest_watch is None:
        return None, None
    return latest_watch[0], HrMaxSource.WATCH


def _trend(points: Sequence[tuple[date, float]], params: EfParameters) -> EfPeriodTrend | None:
    """Theil-Sen line of the (date, EF) points with its interval and verdict, or None with
    too few runs or too short a span (science.md §9).

    x = days since the first run, so the intercept is the line at the first run.
    """
    if len(points) < params.min_runs_for_trend:
        return None
    start_date = min(day for day, _ in points)
    end_date = max(day for day, _ in points)
    span_days = (end_date - start_date).days
    if span_days < params.min_trend_span_days:
        return None
    xy = [((day - start_date).days, ef) for day, ef in points]
    slope, intercept = theil_sen(xy)
    low_slope, high_slope = sen_slope_interval(xy, params.trend_confidence_z)
    low_pct = line_change_pct(low_slope, intercept, span_days)
    high_pct = line_change_pct(high_slope, intercept, span_days)
    return EfPeriodTrend(
        start_date=start_date,
        start_ef=intercept,
        end_date=end_date,
        end_ef=intercept + slope * span_days,
        change_pct=line_change_pct(slope, intercept, span_days),
        change_ci_low_pct=low_pct,
        change_ci_high_pct=high_pct,
        verdict=trend_verdict(low_pct, high_pct),
    )


def _to_point(run: EfPeriodRun) -> EfPoint:
    return EfPoint(
        activity_id=run.activity_id,
        local_date=run.local_date,
        name=run.name,
        ef=run.run.ef,
        decoupling_pct=run.run.decoupling_pct,
        avg_pace_s_per_km=run.run.avg_pace_s_per_km,
        avg_hr=run.run.avg_hr,
        portion_distance_m=run.run.portion.distance_m,
        portion_duration_s=run.run.portion.duration_s,
        reliability=run.run.reliability,
        trend_ef=run.avg_4w,
    )
