"""Read models returned by the analyses: built on demand from the database, never stored.

Shared by the API (serialized to JSON) and, later, the coach (tool results).
SI units: conversions to km or min/km happen only for display, in the front end.
"""

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from coach.analytics.science.ef.ef import DecouplingVerdict, Flag, Reason, Reliability
from coach.domain.models import LabelFamily


class ActivityCard(BaseModel):
    """One run, as shown in a list."""

    model_config = ConfigDict(frozen=True)

    id: int  # database id: used in /api/activities/{id}, may change after a rebuild
    name: str | None  # Garmin Connect name; None: the front shows a default from the date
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


class NeighbourDirection(StrEnum):
    """Which neighbour of a run: the one just before (older) or just after (newer)."""

    PREVIOUS = "previous"
    NEXT = "next"


class ActivityNeighbour(BaseModel):
    """The run just before or after another one, by start time (arrows of the Activity page)."""

    model_config = ConfigDict(frozen=True)

    id: int  # database id, as in ActivityCard: link to /api/activities/{id}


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
    """One label of the catalogue (F10, science.md §3). The front end translates the code."""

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
    # After the warm-up (the first 10 min) is removed: may fall inside the first lap.
    start_time_local: datetime
    end_time_local: datetime
    duration_s: float  # timer time: pauses excluded
    distance_m: float
    # Share of the first lap's timer time kept (0 to 1, 1 when the whole lap is kept):
    # the chart highlights that lap in proportion.
    first_lap_fraction: float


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
    """One eligible run in the EF series, with what the chart tooltip shows."""

    model_config = ConfigDict(frozen=True)

    activity_id: int
    local_date: date
    name: str | None  # Garmin Connect name, as on the activity card
    ef: float
    decoupling_pct: float | None  # None when the portion has a single lap
    # Pace and HR of the analysed portion, not of the whole run. Pace in s/km, as on the
    # activity cards and laps: the API never sends a speed.
    avg_pace_s_per_km: float
    avg_hr: float
    portion_distance_m: float
    portion_duration_s: float  # timer time: pauses excluded
    reliability: Reliability
    # 4-week average (science.md §9): mean EF of the eligible runs of the 28 days ending
    # with this run; None when that window holds fewer than 3 runs (a gap in the line).
    trend_ef: float | None


class TrendLine(BaseModel):
    """Overall trend (science.md §9): the Theil-Sen line at the first and the last run.

    The EF values are those of the line, not of the runs. The front draws a straight
    segment between the two ends.
    """

    model_config = ConfigDict(frozen=True)

    start_date: date
    start_ef: float
    end_date: date
    end_ef: float


class EfSeries(BaseModel):
    """Response of /api/analysis/ef: the EF of the eligible runs of a period."""

    model_config = ConfigDict(frozen=True)

    algorithm_version: str
    points: list[EfPoint]  # oldest first: the order of a chart
    run_count: int  # runs of the period, eligible or not, after the label filter
    eligible_count: int  # eligible runs in the period (runs before it are not counted)
    # Overall trend: None with too few eligible runs or too short a span.
    trend_line: TrendLine | None
    change_pct: float | None  # change along trend_line, in % of its start
    # Conditions of the overall trend, so the front can say why there is none:
    # "3 of 5" runs, or a span shorter than 14 days.
    min_runs_for_trend: int
    min_trend_span_days: int
    has_trend: bool  # trend_line is not None
