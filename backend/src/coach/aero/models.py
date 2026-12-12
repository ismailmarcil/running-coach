"""Contract between Aero and the language model: what it receives, what it must return.

EfCoachContext (EF card of Progress) and ActivityCoachContext (Activity page) are what the
model reads, serialized to JSON. They are built from the same results as the API models
(analytics/services/) but are separate contracts: the two evolve on their own. Values are
already converted, rounded and formatted by the backend (aero/context.py): the model
copies them, it never computes.
"""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from coach.analytics.science.common.hr_max import HrMaxSource
from coach.analytics.science.common.trends import TrendVerdict
from coach.analytics.science.ef.ef import DecouplingVerdict, Flag, Reason, Reliability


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


class CoachRun(BaseModel):
    """The run of the Activity page, as a whole."""

    model_config = ConfigDict(frozen=True)

    id: int  # cited by the model as [run:ID]
    date: date
    name: str | None
    labels: list[str]  # codes, in display order; [] means no label
    distance_km: float  # 2 decimals
    duration: str  # timer time, pauses excluded: "52:10" or "1:42:05"
    pace: str | None  # "6:49 /km"; None when the distance is 0
    avg_hr: int | None  # None for a run without heart rate


class CoachLap(BaseModel):
    """One watch lap, in order (no times of day, no running totals)."""

    model_config = ConfigDict(frozen=True)

    index: int  # 1-based
    distance_km: float  # 2 decimals
    duration: str
    pace: str | None
    avg_hr: int | None
    max_hr: int | None
    trigger: str | None  # why the lap ended: "distance", "manual", "session_end"...


class CoachRunAnalysis(BaseModel):
    """EF and decoupling of the run, or why they are missing."""

    model_config = ConfigDict(frozen=True)

    analysable: bool  # False: no EF, see reasons
    reasons: list[Reason]  # why nothing (or no decoupling) was computed
    # The analysed portion; None without a portion (also given when too short).
    portion_first_lap: int | None  # 1-based lap indexes, both included
    portion_last_lap: int | None
    portion_km: float | None  # 1 decimal
    portion_min: int | None
    ef: float | None  # 2 decimals
    decoupling_pct: float | None  # 1 decimal
    decoupling_verdict: DecouplingVerdict | None
    flags: list[Flag]
    reliability: Reliability | None  # None when not analysable
    # From compute_ef_period, the same rule as Progress; None when not analysable.
    hr_above_ceiling_bpm: int | None  # negative: below the ceiling; None without HR max
    avg_4w: float | None  # 2 decimals; None with fewer than 3 runs in the window
    ef_vs_avg_4w: float | None  # in %, 1 decimal


class CoachHistoryRun(BaseModel):
    """A run of the 8 weeks before the page's run: its totals, and its EF or why not."""

    model_config = ConfigDict(frozen=True)

    id: int
    date: date
    name: str | None
    labels: list[str]
    distance_km: float  # 2 decimals
    duration: str
    pace: str | None
    avg_hr: int | None
    # Analysed run: EF and decoupling; reason is None.
    ef: float | None  # 2 decimals
    decoupling_pct: float | None  # 1 decimal; None when the portion has a single lap
    decoupling_verdict: DecouplingVerdict | None
    # Run not analysed: its first reason; the three fields above are None.
    reason: Reason | None


class ActivityCoachContext(BaseModel):
    """What Aero receives for the Activity page: one run, its laps, its analysis, history."""

    model_config = ConfigDict(frozen=True)

    run: CoachRun
    laps: list[CoachLap]
    analysis: CoachRunAnalysis
    profile: CoachProfile
    history: list[CoachHistoryRun]  # oldest first; never the run itself nor a later run


class CoachAnswer(BaseModel):
    """What the model must return (JSON). Anything else is rejected, never shown."""

    model_config = ConfigDict(frozen=True)

    headline: str = Field(min_length=1)  # one sentence with the main point
    answer: str = Field(min_length=1)  # 60 to 120 words of prose, runs cited as [run:ID]
