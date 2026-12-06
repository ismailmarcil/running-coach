"""Domain objects: what a FIT file holds, and the label families (F10).

Pure data with no dependency: SI units (m, s, m/s, bpm), instants in aware UTC.
Values are the summaries computed by the watch, never recomputed from the points.
"""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum


class LabelFamily(StrEnum):
    """Family of a run label (science.md §3). Fixed in the code: the analysis depends on it.

    The labels themselves (the catalogue) are in the database and may grow; each belongs
    to exactly one family. The values are those stored in labels.family.
    """

    AEROBIC = "aerobic"  # no heart-rate ceiling check
    NON_AEROBIC = "non_aerobic"  # the run is excluded from the analysis
    CONTEXT = "context"  # no effect on eligibility


@dataclass(frozen=True)
class Lap:
    """One lap as recorded by the watch (often 1 km, or one interval repetition)."""

    index: int  # 1-based, in time order
    start_time_utc: datetime
    end_time_utc: datetime
    distance_m: float
    timer_time_s: float  # pauses excluded
    elapsed_time_s: float  # pauses included
    avg_speed_mps: float | None
    avg_hr: int | None
    max_hr: int | None
    trigger: str | None  # why the lap ended: "distance", "manual", "session_end"...


@dataclass(frozen=True)
class Record:
    """One point of the run, as recorded by the watch (often every few seconds, not 1 Hz).

    Stored as found in the FIT: no cleaning (a 0 bpm stays 0), done later by the analyses.
    """

    index: int  # 1-based, in time order, among the kept points
    lap_index: int | None  # lap the point belongs to; None only if the run has no lap
    time_utc: datetime
    timer_segment: int  # 1-based: number of timer starts at or before the point
    heart_rate: int | None
    speed_mps: float | None
    distance_m: float | None  # cumulative from the start, as in the FIT


@dataclass(frozen=True)
class ParsedActivity:
    """One running activity: the watch summary of the whole run, its laps and its points."""

    device_serial: int | None  # with time_created: identifies the same run across sources
    time_created: datetime
    sport: str
    sub_sport: str | None
    start_time_utc: datetime
    start_time_local: datetime  # naive wall-clock time where the run took place
    distance_m: float
    timer_time_s: float  # pauses excluded: the "duration" used by the analyses
    elapsed_time_s: float  # pauses included
    avg_speed_mps: float | None
    avg_hr: int | None
    max_hr: int | None
    # Maximum heart rate set in the watch on the day of the run (not the max of this run).
    watch_hr_max: int | None
    laps: tuple[Lap, ...]
    records: tuple[Record, ...]
    skipped_records: int  # points not kept (no timestamp): counted, not stored

    @property
    def has_hr(self) -> bool:
        return self.avg_hr is not None

    @property
    def local_date(self) -> date:
        """Day of the run in local time: decides which day and ISO week it belongs to."""
        return self.start_time_local.date()

    @property
    def iso_year(self) -> int:
        return self.local_date.isocalendar().year

    @property
    def iso_week(self) -> int:
        return self.local_date.isocalendar().week
