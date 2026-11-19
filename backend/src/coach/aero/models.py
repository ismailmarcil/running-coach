"""Contract between Aero and the language model: what it receives, what it must return.

EfCoachContext is what the model reads, serialized to JSON. It is built from the same
results as the API models (analytics/services/progress.py) but is a separate contract:
the two evolve on their own. Values are already rounded and formatted by the backend
(aero/context.py): the model copies them, it never computes.
"""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from coach.analytics.science.ef import DecouplingVerdict, Flag, Reason, Reliability
from coach.analytics.science.trends import TrendVerdict
from coach.analytics.services.progress import HrMaxSource


class CoachPeriod(BaseModel):
    model_config = ConfigDict(frozen=True)

    start: date  # local dates, both included
    end: date


class CoachProfile(BaseModel):
    model_config = ConfigDict(frozen=True)

    hr_max_bpm: int | None  # None: unknown (no entered value, no watch value)
    hr_max_source: HrMaxSource | None
    aerobic_ceiling_bpm: int | None


class CoachTrend(BaseModel):
    """Change of EF along the Theil-Sen line over the period, with its 95 % interval."""

    model_config = ConfigDict(frozen=True)

    change_pct: float
    change_ci_low_pct: float
    change_ci_high_pct: float
    verdict: TrendVerdict


class CoachEligibleRun(BaseModel):
    """One run of the chart. Speed, HR and EF are those of the analysed portion."""

    model_config = ConfigDict(frozen=True)

    id: int  # cited by the model as [run:ID]
    date: date
    name: str | None
    labels: list[str]
    ef: float  # 2 decimals
    decoupling_pct: float | None  # 1 decimal; None when the portion has a single lap
    decoupling_verdict: DecouplingVerdict | None  # None when decoupling_pct is None
    pace: str  # "6:49 /km"
    avg_hr: int
    portion_km: float  # 1 decimal
    portion_min: int
    hr_above_ceiling_bpm: int | None  # negative: below the ceiling; None without HR max
    avg_4w: float | None  # 2 decimals; None with fewer than 3 runs in the window
    ef_vs_avg_4w: float | None  # in %, 1 decimal
    flags: list[Flag]
    reliability: Reliability


class CoachExcludedRun(BaseModel):
    """A run of the period that is not in the chart, with why."""

    model_config = ConfigDict(frozen=True)

    id: int
    date: date
    name: str | None
    labels: list[str]
    distance_km: float  # 1 decimal
    reason: Reason


class EfCoachContext(BaseModel):
    """What Aero receives for the EF card of Progress: one period, one filter."""

    model_config = ConfigDict(frozen=True)

    period: CoachPeriod
    # The run types selected on the card, "unlabelled" included; [] means all runs.
    filter: list[str]
    profile: CoachProfile
    run_count: int  # runs of the period, eligible or not, after the filter
    eligible_count: int
    trend: CoachTrend | None  # None without a trend line: the model is not called
    eligible_runs: list[CoachEligibleRun]  # oldest first
    excluded_runs: list[CoachExcludedRun]  # oldest first


class CoachAnswer(BaseModel):
    """What the model must return (JSON). Anything else is rejected, never shown."""

    model_config = ConfigDict(frozen=True)

    headline: str = Field(min_length=1)  # one sentence with the main point
    answer: str = Field(min_length=1)  # 60 to 120 words of prose, runs cited as [run:ID]
