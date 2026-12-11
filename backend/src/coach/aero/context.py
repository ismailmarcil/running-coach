"""Contexts of Aero: the results of analytics, shaped for the model, one per place.

No calculation here: every value comes from the services of analytics, the same
functions as the pages (compute_ef_period for Progress; get_activity_detail,
get_activity_analysis, list_activity_cards and compute_ef_period for the Activity page).
This module only copies, converts units (m -> km, s -> min), rounds and formats, so the
model can quote the numbers as they are.
"""

from collections.abc import Collection
from datetime import date, timedelta

from sqlalchemy.orm import Session

from coach.aero.models import (
    ActivityCoachContext,
    CoachEligibleRun,
    CoachExcludedRun,
    CoachHistoryRun,
    CoachLap,
    CoachPeriod,
    CoachProfile,
    CoachRun,
    CoachRunAnalysis,
    CoachTrend,
    EfCoachContext,
)
from coach.analytics.models import ActivityAnalysis, ActivityCard, LapSummary
from coach.analytics.science.common.parameters import EfParameters
from coach.analytics.services.activities import get_activity_detail, list_activity_cards
from coach.analytics.services.analysis import get_activity_analysis
from coach.analytics.services.progress import (
    EfPeriod,
    EfPeriodExcluded,
    EfPeriodRun,
    EfPeriodTrend,
    compute_ef_period,
)

UNLABELLED = "unlabelled"  # the "no label" choice of the filter, as the front names it

# History of the Activity page: the 8 weeks that end on the run's day. A choice of
# context for Aero, not a parameter of an analysis (hence not in parameters.py).
HISTORY_DAYS = 56


def build_ef_context(
    session: Session,
    date_from: date,
    date_to: date,
    params: EfParameters,
    labels: Collection[str] = (),
    unlabelled: bool = False,
) -> EfCoachContext:
    """The context Aero receives for the EF of a period, with the same filter as the card."""
    period = compute_ef_period(session, date_from, date_to, params, labels, unlabelled)
    return EfCoachContext(
        period=CoachPeriod(start=date_from, end=date_to),
        # Sorted: the same filter always gives the same context, hence the same cache key.
        filter=sorted(labels) + ([UNLABELLED] if unlabelled else []),
        profile=_to_profile(period),
        run_count=period.run_count,
        eligible_count=len(period.runs),
        trend=None if period.trend is None else _to_trend(period.trend),
        eligible_runs=[_to_eligible(run) for run in period.runs],
        excluded_runs=[_to_excluded(run) for run in period.excluded],
    )


def build_activity_context(
    session: Session, activity_id: int, params: EfParameters
) -> ActivityCoachContext | None:
    """The context Aero receives for one run, or None if the id is unknown.

    History: the runs of the HISTORY_DAYS days that end on the run's day, oldest first,
    without the run itself nor the runs started after it (the same day): the text of an
    old run does not change when new runs arrive.
    """
    detail = get_activity_detail(session, activity_id)
    analysis = get_activity_analysis(session, activity_id, params)
    if detail is None or analysis is None:
        return None
    card = detail.card
    run_date = card.start_time_local.date()
    date_from = run_date - timedelta(days=HISTORY_DAYS - 1)

    # One pass on the whole window: EF or reason of each history run, and the values of
    # the run itself that only the period knows (4-week average, gap to the ceiling).
    period = compute_ef_period(session, date_from, run_date, params)
    eligible = {run.activity_id: run for run in period.runs}
    excluded = {run.activity_id: run for run in period.excluded}

    # Cards are newest first: reversed, then cut at the run.
    cards = list_activity_cards(session, date_from, run_date)
    history = [
        _to_history(other, eligible.get(other.id), excluded.get(other.id))
        for other in reversed(cards)
        if other.id != card.id and other.start_time_local < card.start_time_local
    ]
    return ActivityCoachContext(
        run=CoachRun(
            id=card.id,
            date=run_date,
            name=card.name,
            labels=detail.labels,
            distance_km=round(card.distance_m / 1000, 2),
            duration=format_duration(card.duration_s),
            pace=_format_pace(card.avg_pace_s_per_km),
            avg_hr=card.avg_hr,
        ),
        laps=[_to_lap(lap) for lap in detail.laps],
        analysis=_to_run_analysis(analysis, eligible.get(card.id)),
        profile=_to_profile(period),
        history=history,
    )


def _to_profile(period: EfPeriod) -> CoachProfile:
    return CoachProfile(
        hr_max_bpm=period.hr_max_bpm,
        hr_max_source=period.hr_max_source,
        aerobic_ceiling_bpm=_round_int(period.aerobic_ceiling_bpm),
    )


def _to_trend(trend: EfPeriodTrend) -> CoachTrend:
    return CoachTrend(
        change_pct=round(trend.change_pct, 1),
        change_ci_low_pct=round(trend.change_ci_low_pct, 1),
        change_ci_high_pct=round(trend.change_ci_high_pct, 1),
        verdict=trend.verdict,
    )


def _to_eligible(run: EfPeriodRun) -> CoachEligibleRun:
    values = run.run
    return CoachEligibleRun(
        id=run.activity_id,
        date=run.local_date,
        name=run.name,
        labels=list(run.labels),
        ef=round(values.ef, 2),
        decoupling_pct=_round(values.decoupling_pct, 1),
        decoupling_verdict=values.decoupling_verdict,
        pace=format_pace(values.avg_pace_s_per_km),
        avg_hr=round(values.avg_hr),
        portion_km=round(values.portion.distance_m / 1000, 1),
        portion_min=round(values.portion.duration_s / 60),
        hr_above_ceiling_bpm=_round_int(run.hr_above_ceiling_bpm),
        avg_4w=_round(run.avg_4w, 2),
        ef_vs_avg_4w=_round(run.ef_vs_avg_4w_pct, 1),
        flags=list(run.flags),
        reliability=values.reliability,
    )


def _to_excluded(run: EfPeriodExcluded) -> CoachExcludedRun:
    return CoachExcludedRun(
        id=run.activity_id,
        date=run.local_date,
        name=run.name,
        labels=list(run.labels),
        distance_km=round(run.distance_m / 1000, 1),
        reason=run.reason,
    )


def _to_lap(lap: LapSummary) -> CoachLap:
    return CoachLap(
        index=lap.index,
        distance_km=round(lap.distance_m / 1000, 2),
        duration=format_duration(lap.duration_s),
        pace=_format_pace(lap.avg_pace_s_per_km),
        avg_hr=lap.avg_hr,
        max_hr=lap.max_hr,
        trigger=lap.trigger,
    )


def _to_run_analysis(
    analysis: ActivityAnalysis, period_run: EfPeriodRun | None
) -> CoachRunAnalysis:
    """The analysis of the page's run; period_run is None when it is not analysable."""
    portion = analysis.portion
    return CoachRunAnalysis(
        analysable=analysis.analysable,
        reasons=analysis.reasons,
        portion_first_lap=None if portion is None else portion.first_lap,
        portion_last_lap=None if portion is None else portion.last_lap,
        portion_km=None if portion is None else round(portion.distance_m / 1000, 1),
        portion_min=None if portion is None else round(portion.duration_s / 60),
        ef=_round(analysis.ef, 2),
        decoupling_pct=_round(analysis.decoupling_pct, 1),
        decoupling_verdict=analysis.decoupling_verdict,
        flags=analysis.flags,
        reliability=analysis.reliability,
        hr_above_ceiling_bpm=None
        if period_run is None
        else _round_int(period_run.hr_above_ceiling_bpm),
        avg_4w=None if period_run is None else _round(period_run.avg_4w, 2),
        ef_vs_avg_4w=None if period_run is None else _round(period_run.ef_vs_avg_4w_pct, 1),
    )


def _to_history(
    card: ActivityCard,
    period_run: EfPeriodRun | None,
    period_excluded: EfPeriodExcluded | None,
) -> CoachHistoryRun:
    """A history run: its card, joined by id with its EF (analysed) or its reason (not)."""
    values = None if period_run is None else period_run.run
    if period_run is not None:
        labels = list(period_run.labels)
    elif period_excluded is not None:
        labels = list(period_excluded.labels)
    else:
        labels = []  # not expected: the period and the cards cover the same days
    return CoachHistoryRun(
        id=card.id,
        date=card.start_time_local.date(),
        name=card.name,
        labels=labels,
        distance_km=round(card.distance_m / 1000, 2),
        duration=format_duration(card.duration_s),
        pace=_format_pace(card.avg_pace_s_per_km),
        avg_hr=card.avg_hr,
        ef=None if values is None else round(values.ef, 2),
        decoupling_pct=None if values is None else _round(values.decoupling_pct, 1),
        decoupling_verdict=None if values is None else values.decoupling_verdict,
        reason=None if period_excluded is None else period_excluded.reason,
    )


def format_pace(s_per_km: float) -> str:
    """Pace in s/km -> "6:49 /km", rounded to the second (never "6:60")."""
    minutes, seconds = divmod(round(s_per_km), 60)
    return f"{minutes}:{seconds:02d} /km"


def format_duration(seconds: float) -> str:
    """Duration in s -> "52:10", or "1:42:05" from one hour, rounded to the second."""
    hours, rest = divmod(round(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def _format_pace(s_per_km: float | None) -> str | None:
    return None if s_per_km is None else format_pace(s_per_km)


def _round(value: float | None, digits: int) -> float | None:
    return None if value is None else round(value, digits)


def _round_int(value: float | None) -> int | None:
    return None if value is None else round(value)
