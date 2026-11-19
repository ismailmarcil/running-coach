"""Context of the EF card of Progress: the period's results, shaped for the model.

No calculation here: every value comes from compute_ef_period (analytics), the same
function as the Progress page. This module only copies, converts units (m -> km,
s -> min), rounds and formats, so the model can quote the numbers as they are.
"""

from collections.abc import Collection
from datetime import date

from sqlalchemy.orm import Session

from coach.aero.models import (
    CoachEligibleRun,
    CoachExcludedRun,
    CoachPeriod,
    CoachProfile,
    CoachTrend,
    EfCoachContext,
)
from coach.analytics.science.parameters import EfParameters
from coach.analytics.services.progress import (
    EfPeriodExcluded,
    EfPeriodRun,
    EfPeriodTrend,
    compute_ef_period,
)

UNLABELLED = "unlabelled"  # the "no label" choice of the filter, as the front names it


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
        profile=CoachProfile(
            hr_max_bpm=period.hr_max_bpm,
            hr_max_source=period.hr_max_source,
            aerobic_ceiling_bpm=_round_int(period.aerobic_ceiling_bpm),
        ),
        run_count=period.run_count,
        eligible_count=len(period.runs),
        trend=None if period.trend is None else _to_trend(period.trend),
        eligible_runs=[_to_eligible(run) for run in period.runs],
        excluded_runs=[_to_excluded(run) for run in period.excluded],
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


def format_pace(s_per_km: float) -> str:
    """Pace in s/km -> "6:49 /km", rounded to the second (never "6:60")."""
    minutes, seconds = divmod(round(s_per_km), 60)
    return f"{minutes}:{seconds:02d} /km"


def _round(value: float | None, digits: int) -> float | None:
    return None if value is None else round(value, digits)


def _round_int(value: float | None) -> int | None:
    return None if value is None else round(value)
