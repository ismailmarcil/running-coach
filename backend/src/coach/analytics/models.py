"""Read models returned by the analyses: built on demand from the database, never stored.

Shared by the API (serialized to JSON) and, later, the coach (tool results).
SI units: conversions to km or min/km happen only for display, in the front end.
"""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from coach.analytics.ef import DecouplingVerdict, Flag, Reason, Reliability
from coach.domain.models import LabelFamily


class ActivityCard(BaseModel):
    """One run, as shown in a list."""

    model_config = ConfigDict(frozen=True)

    id: int  # database id: used in /api/activities/{id}, may change after a rebuild
    title: str  # Garmin Connect name, else "Course du <local date>"
    start_time_local: datetime  # naive wall-clock time where the run took place
    distance_m: float
    duration_s: float  # timer time: pauses excluded
    avg_pace_s_per_km: float | None  # None when the distance is 0
    avg_hr: int | None


class LapSummary(BaseModel):
    """One lap of a run, as shown in the detail view."""

    model_config = ConfigDict(frozen=True)

    index: int  # 1-based
    start_time_local: datetime
    end_time_local: datetime
    distance_m: float
    duration_s: float
    avg_pace_s_per_km: float | None
    avg_hr: int | None
    max_hr: int | None
    trigger: str | None  # why the lap ended: "distance", "manual", "session_end"...
    # Running totals over the previous laps, in lap order; the first lap starts at 0.
    # The last end_distance_m may differ by a few meters from the run's distance (watch rounding).
    start_distance_m: float
    end_distance_m: float
    start_duration_s: float  # timer time: pauses excluded
    end_duration_s: float


class ActivityDetail(BaseModel):
    """One run with all its laps."""

    model_config = ConfigDict(frozen=True)

    card: ActivityCard
    laps: list[LapSummary]
    labels: list[str]  # codes of the labels set by the user (F10), in display order


class WeekSummary(BaseModel):
    """Totals of one ISO week (Monday to Sunday, by local date), with its runs."""

    model_config = ConfigDict(frozen=True)

    iso_year: int  # may differ from the calendar year around January 1st
    iso_week: int
    week_start: date  # Monday
    distance_m: float
    duration_s: float  # timer time: pauses excluded
    run_count: int
    is_complete: bool  # False for the current week (and later ones)
    activities: list[ActivityCard]  # newest first; empty for a week without runs


class WeekList(BaseModel):
    """Response of /api/weeks: an object rather than a bare list, so fields can be added."""

    model_config = ConfigDict(frozen=True)

    weeks: list[WeekSummary]  # newest first, no gap


class Label(BaseModel):
    """One label of the catalogue (F10, science.md §4). The front end translates the code."""

    model_config = ConfigDict(frozen=True)

    code: str  # "easy", "intervals"...
    family: LabelFamily  # aerobic, non_aerobic or context: its effect on the analysis
    display_order: int  # order in the menus, families grouped


class ActivityLabels(BaseModel):
    """The labels of one run: body of PUT /api/activities/{id}/labels, and its response."""

    model_config = ConfigDict(frozen=True)

    labels: list[str]  # label codes; the PUT replaces the whole set


class HrMaxProfile(BaseModel):
    """What is known about the runner's HR max (F9), each value with its source.

    Data only: which value an analysis uses is decided by the analysis (entered first,
    else the watch value recorded in each run's own FIT file).
    """

    model_config = ConfigDict(frozen=True)

    entered_bpm: int | None  # entered by the user (coach profile --hr-max); None if not
    latest_watch_bpm: int | None  # set in the watch, from the most recent run that has it
    latest_watch_date: date | None  # local date of that run


class AnalysisPortion(BaseModel):
    """The steady portion of a run the EF is computed on: which laps, and when."""

    model_config = ConfigDict(frozen=True)

    first_lap: int  # 1-based lap indexes, both included
    last_lap: int
    lap_count: int
    start_time_local: datetime
    end_time_local: datetime
    duration_s: float  # timer time: pauses excluded


class ActivityAnalysis(BaseModel):
    """EF and decoupling of one run (science.md, algorithm ef-1). Codes only, no sentences."""

    model_config = ConfigDict(frozen=True)

    activity_id: int
    algorithm_version: str
    analysable: bool  # False: no EF, see reasons
    reasons: list[Reason]  # why nothing (or no decoupling) was computed
    portion: AnalysisPortion | None  # also given when too short
    ef: float | None  # metres per heartbeat
    decoupling_pct: float | None
    decoupling_verdict: DecouplingVerdict | None  # None when there is no decoupling
    flags: list[Flag]
    reliability: Reliability | None  # None when not analysable


class EfPoint(BaseModel):
    """One eligible run in the EF series."""

    model_config = ConfigDict(frozen=True)

    activity_id: int
    local_date: date
    ef: float
    reliability: Reliability
    # Rolling mean of the EF of the eligible runs over the trend window ending with this run;
    # None when the period has too few eligible runs for a trend.
    trend_ef: float | None


class EfSeries(BaseModel):
    """Response of /api/analysis/ef: the EF of the eligible runs of a period."""

    model_config = ConfigDict(frozen=True)

    algorithm_version: str
    points: list[EfPoint]  # oldest first: the order of a chart
    eligible_count: int  # eligible runs in the period (runs before it are not counted)
    min_runs_for_trend: int  # lets the front say "3 of 5"
    has_trend: bool  # eligible_count >= min_runs_for_trend
