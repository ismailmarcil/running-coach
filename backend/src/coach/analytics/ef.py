"""Efficiency factor (EF) and decoupling of one run, algorithm ef-1 (science.md §2 to §12).

Pure functions on segments: no database, no configuration. The caller loads the run,
builds its segments, calls analyse_run and attaches the result to the run's identity.
The trend over several runs (rolling_mean_ef) works on dated EF values, also pure.
"""

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum

from coach.analytics.parameters import EfParameters
from coach.domain.models import LabelFamily, Lap

TREADMILL = "treadmill"  # both a FIT sub_sport and a context label (science.md §11)


class Reason(StrEnum):
    """Why EF or decoupling was not computed (science.md §11)."""

    EXCLUDED_BY_LABEL = "excluded_by_label"
    NO_STEADY_PORTION = "no_steady_portion"
    TOO_SHORT = "too_short"
    NOT_ENOUGH_LAPS = "not_enough_laps"  # decoupling only: the EF is still given


class Flag(StrEnum):
    """Why a computed result may be less reliable (science.md §11)."""

    HILLY = "hilly"
    UNEVEN_TERRAIN = "uneven_terrain"
    FEW_LAPS = "few_laps"
    TREADMILL = "treadmill"
    HR_MAX_UNKNOWN = "hr_max_unknown"
    GRADE_UNKNOWN = "grade_unknown"


class DecouplingVerdict(StrEnum):
    """Reading of the decoupling (science.md §7.2), so that no client applies a threshold."""

    NEGATIVE = "negative"
    STABLE = "stable"
    DRIFT = "drift"


class Reliability(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass(frozen=True)
class RunLabel:
    """A label set on the run (science.md §4), with its family from the catalogue."""

    code: str
    family: LabelFamily


@dataclass(frozen=True)
class Segment:
    """The unit of calculation (science.md §2.1): one lap in ef-1."""

    lap_index: int  # the lap it comes from: lets the result name the laps of the portion
    start_utc: datetime
    end_utc: datetime
    duration_s: float  # timer time: pauses excluded
    distance_m: float
    avg_speed_mps: float | None
    avg_hr: float | None
    ascent_m: float | None  # None when unknown, never 0
    descent_m: float | None


@dataclass(frozen=True)
class Grade:
    ascent_m: float
    descent_m: float
    mean_abs_grade_pct: float  # (ascent + descent) / distance × 100


@dataclass(frozen=True)
class Portion:
    """The steady, aerobic part of the run on which EF and decoupling are computed."""

    first_lap: int
    last_lap: int
    lap_count: int
    start_utc: datetime
    end_utc: datetime
    duration_s: float


@dataclass(frozen=True)
class RunAnalysis:
    algorithm_version: str
    analysable: bool  # False: no EF; see reasons
    reasons: tuple[Reason, ...]
    portion: Portion | None  # also given when too short
    ef: float | None  # metres per heartbeat
    decoupling_pct: float | None
    decoupling_verdict: DecouplingVerdict | None  # None when there is no decoupling
    flags: tuple[Flag, ...]
    reliability: Reliability | None  # None when not analysable


# --- Segments --------------------------------------------------------------------------


def segments_from_laps(laps: Sequence[Lap]) -> list[Segment]:
    """One segment per lap, in order; laps of 0 m (double press of the button) are dropped."""
    return [
        Segment(
            lap_index=lap.index,
            start_utc=lap.start_time_utc,
            end_utc=lap.end_time_utc,
            duration_s=lap.timer_time_s,
            distance_m=lap.distance_m,
            avg_speed_mps=lap.avg_speed_mps,
            avg_hr=lap.avg_hr,
            ascent_m=lap.ascent_m,
            descent_m=lap.descent_m,
        )
        for lap in laps
        if lap.distance_m > 0
    ]


def _known(value: float | None) -> float:
    """The value, for functions that only receive usable segments (speed and HR present)."""
    if value is None:
        raise ValueError("segment value missing: only usable segments are accepted")
    return value


def _total_duration(segments: Sequence[Segment]) -> float:
    return sum(s.duration_s for s in segments)


# --- Heart rate ceiling and usable laps (science.md §3, §5.1) ----------------------------


def choose_hr_max(entered_bpm: int | None, watch_bpm: int | None) -> int | None:
    """The HR max entered by the user, else the one set in the watch on the day of the run."""
    return entered_bpm if entered_bpm is not None else watch_bpm


def aerobic_ceiling(hr_max: int | None, params: EfParameters) -> float | None:
    """Highest average HR of an aerobic lap, or None when HR max is unknown."""
    return None if hr_max is None else hr_max * params.aerobic_ceiling_fraction


def is_usable(segment: Segment, ceiling: float | None) -> bool:
    """Has a speed and a HR, and the HR is at or below the ceiling (when there is one)."""
    if segment.avg_speed_mps is None or segment.avg_speed_mps <= 0 or segment.avg_hr is None:
        return False
    return ceiling is None or segment.avg_hr <= ceiling


# --- Steadiness and portion (science.md §5) ---------------------------------------------


def speed_cv(segments: Sequence[Segment]) -> float:
    """Coefficient of variation of the speeds, weighted by duration (population variance)."""
    total = _total_duration(segments)
    mean = sum(_known(s.avg_speed_mps) * s.duration_s for s in segments) / total
    variance = sum((_known(s.avg_speed_mps) - mean) ** 2 * s.duration_s for s in segments) / total
    return math.sqrt(variance) / mean


# O(n³): n² windows, each O(n) for the CV. Fine with one segment per lap (n ≤ 50), too
# slow at point granularity (n ≈ 3,600 to 7,200). The CV is not monotonic when a window
# grows, so a plain sliding window does not work. Technical debt noted in spec.md.
def find_portion(
    segments: Sequence[Segment], ceiling: float | None, params: EfParameters
) -> list[Segment]:
    """Longest steady sequence of consecutive usable segments; earliest on a tie; [] if none."""
    best: list[Segment] = []
    best_duration = 0.0
    for start in range(len(segments)):
        for end in range(start, len(segments)):
            if not is_usable(segments[end], ceiling):
                break  # an unusable segment ends every sequence that starts at `start`
            candidate = list(segments[start : end + 1])
            duration = _total_duration(candidate)
            # Strictly longer only: on a tie, the earlier sequence stays. The duration is
            # tested first, so speed_cv never receives a zero total duration.
            if duration > best_duration and speed_cv(candidate) <= params.max_speed_cv:
                best, best_duration = candidate, duration
    return best


# --- EF and decoupling (science.md §6, §7) ----------------------------------------------


def efficiency_factor(segments: Sequence[Segment]) -> float:
    """Mean speed (m/min) / mean HR (bpm), i.e. metres per heartbeat."""
    total = _total_duration(segments)
    speed_m_per_min = sum(s.distance_m for s in segments) / total * 60
    mean_hr = sum(_known(s.avg_hr) * s.duration_s for s in segments) / total
    return speed_m_per_min / mean_hr


def _part(segment: Segment, start: float, end: float) -> Segment:
    """The fraction [start, end] (0 to 1, in timer time) of a segment, same speed and HR."""
    fraction = end - start
    span = segment.end_utc - segment.start_utc
    return Segment(
        lap_index=segment.lap_index,
        start_utc=segment.start_utc + span * start,
        end_utc=segment.start_utc + span * end,
        duration_s=segment.duration_s * fraction,
        distance_m=segment.distance_m * fraction,
        avg_speed_mps=segment.avg_speed_mps,
        avg_hr=segment.avg_hr,
        ascent_m=None if segment.ascent_m is None else segment.ascent_m * fraction,
        descent_m=None if segment.descent_m is None else segment.descent_m * fraction,
    )


def split_halves(segments: Sequence[Segment]) -> tuple[list[Segment], list[Segment]]:
    """Split at the middle of the duration; the segment containing it is shared by time."""
    middle = _total_duration(segments) / 2
    first: list[Segment] = []
    second: list[Segment] = []
    elapsed = 0.0
    for segment in segments:
        if elapsed + segment.duration_s <= middle:
            first.append(segment)
        elif elapsed >= middle:
            second.append(segment)
        else:
            cut = (middle - elapsed) / segment.duration_s
            first.append(_part(segment, 0.0, cut))
            second.append(_part(segment, cut, 1.0))
        elapsed += segment.duration_s
    return first, second


def decoupling_pct(first: Sequence[Segment], second: Sequence[Segment]) -> float:
    """(EF first half − EF second half) / EF first half × 100; negative values are kept."""
    ef_first = efficiency_factor(first)
    return (ef_first - efficiency_factor(second)) / ef_first * 100


def decoupling_verdict(pct: float | None, params: EfParameters) -> DecouplingVerdict | None:
    """negative below 0, stable from 0 to below the threshold, drift at or above; None if none."""
    if pct is None:
        return None
    if pct < 0:
        return DecouplingVerdict.NEGATIVE
    if pct < params.good_decoupling_pct:
        return DecouplingVerdict.STABLE
    return DecouplingVerdict.DRIFT


# --- Grade (science.md §8) --------------------------------------------------------------


def measure_grade(segments: Sequence[Segment]) -> Grade | None:
    """Gain, loss and mean absolute grade; None if any segment lacks gain or loss."""
    if any(s.ascent_m is None or s.descent_m is None for s in segments):
        return None
    ascent = sum(_known(s.ascent_m) for s in segments)
    descent = sum(_known(s.descent_m) for s in segments)
    distance = sum(s.distance_m for s in segments)
    return Grade(ascent, descent, (ascent + descent) / distance * 100)


# --- Flags and reliability (science.md §11) ---------------------------------------------


def reliability(flags: Sequence[Flag]) -> Reliability:
    """No flag: high; one: medium; two or more: low."""
    if not flags:
        return Reliability.HIGH
    return Reliability.MEDIUM if len(flags) == 1 else Reliability.LOW


# --- Orchestration (science.md §9) ------------------------------------------------------


def _portion(segments: Sequence[Segment]) -> Portion:
    return Portion(
        first_lap=segments[0].lap_index,
        last_lap=segments[-1].lap_index,
        lap_count=len(segments),
        start_utc=segments[0].start_utc,
        end_utc=segments[-1].end_utc,
        duration_s=_total_duration(segments),
    )


def _not_analysable(reason: Reason, portion: Portion | None, params: EfParameters) -> RunAnalysis:
    return RunAnalysis(
        algorithm_version=params.algorithm_version,
        analysable=False,
        reasons=(reason,),
        portion=portion,
        ef=None,
        decoupling_pct=None,
        decoupling_verdict=None,
        flags=(),
        reliability=None,
    )


def analyse_run(
    segments: Sequence[Segment],
    hr_max: int | None,
    sub_sport: str | None,
    params: EfParameters,
    labels: frozenset[RunLabel] = frozenset(),
) -> RunAnalysis:
    """EF and decoupling of one run, from its ordered segments (science.md §9)."""
    # 2. Labels, by family: a non-aerobic one always wins; an aerobic one skips the
    # ceiling check. Context labels change nothing here (treadmill adds a flag, step 8).
    families = {label.family for label in labels}
    if LabelFamily.NON_AEROBIC in families:
        return _not_analysable(Reason.EXCLUDED_BY_LABEL, None, params)
    skip_ceiling = LabelFamily.AEROBIC in families

    # 3. Aerobic ceiling.
    ceiling = None if skip_ceiling else aerobic_ceiling(hr_max, params)

    # 4. Portion.
    portion = find_portion(segments, ceiling, params)
    if not portion:
        return _not_analysable(Reason.NO_STEADY_PORTION, None, params)
    if _total_duration(portion) < params.min_portion_duration_s:
        return _not_analysable(Reason.TOO_SHORT, _portion(portion), params)

    # 5. EF.
    ef = efficiency_factor(portion)

    # 6. Decoupling, with at least 2 laps.
    reasons: list[Reason] = []
    halves: tuple[list[Segment], list[Segment]] | None = None
    decoupling: float | None = None
    if len(portion) >= params.min_laps_for_decoupling:
        halves = split_halves(portion)
        decoupling = decoupling_pct(*halves)
    else:
        reasons.append(Reason.NOT_ENOUGH_LAPS)

    # 7. Grade of the portion and of each half.
    portion_grade = measure_grade(portion)
    half_grades = None if halves is None else (measure_grade(halves[0]), measure_grade(halves[1]))

    # 8. Flags, in the order of science.md §11.
    flags: list[Flag] = []
    if portion_grade is not None and portion_grade.mean_abs_grade_pct > params.hilly_grade_pct:
        flags.append(Flag.HILLY)
    if half_grades is not None and half_grades[0] is not None and half_grades[1] is not None:
        gap = abs(half_grades[0].mean_abs_grade_pct - half_grades[1].mean_abs_grade_pct)
        if gap > params.uneven_halves_grade_pct:
            flags.append(Flag.UNEVEN_TERRAIN)
    if len(portion) < params.few_laps_below:
        flags.append(Flag.FEW_LAPS)
    if sub_sport == TREADMILL or any(label.code == TREADMILL for label in labels):
        flags.append(Flag.TREADMILL)
    if hr_max is None and not skip_ceiling:  # an aerobic label leaves nothing unchecked
        flags.append(Flag.HR_MAX_UNKNOWN)
    if portion_grade is None or (half_grades is not None and None in half_grades):
        flags.append(Flag.GRADE_UNKNOWN)

    # 9. Result.
    return RunAnalysis(
        algorithm_version=params.algorithm_version,
        analysable=True,
        reasons=tuple(reasons),
        portion=_portion(portion),
        ef=ef,
        decoupling_pct=decoupling,
        decoupling_verdict=decoupling_verdict(decoupling, params),
        flags=tuple(flags),
        reliability=reliability(flags),
    )


def rolling_mean_ef(points: Sequence[tuple[date, float]], window_days: int) -> list[float]:
    """For each (local date, EF), the mean EF of the points in (date - window, date].

    The point itself is included, and so are the other runs of the same day. A plain mean,
    one value per run: these are runs, not a time series. Order of the input is kept.
    """
    window = timedelta(days=window_days)
    return [
        statistics.mean(ef for other_day, ef in points if day - window < other_day <= day)
        for day, _ in points
    ]
