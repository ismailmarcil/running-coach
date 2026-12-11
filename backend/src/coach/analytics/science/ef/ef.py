"""Efficiency factor (EF) and decoupling of one run, algorithm ef-1 (science.md §1 to §8).

Pure functions on segments: no database, no configuration. The caller loads the run,
builds its segments, calls analyse_run and attaches the result to the run's identity.
Trends over several runs are in trends.py.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from coach.analytics.science.common.pace import pace_s_per_km
from coach.analytics.science.common.parameters import EfParameters
from coach.domain.models import LabelFamily, Lap

TREADMILL = "treadmill"  # both a FIT sub_sport and a context label (science.md §8)


class Reason(StrEnum):
    """Why EF or decoupling was not computed (science.md §3, §4, §6)."""

    EXCLUDED_BY_LABEL = "excluded_by_label"
    NO_STEADY_PORTION = "no_steady_portion"
    TOO_SHORT = "too_short"
    NOT_ENOUGH_LAPS = "not_enough_laps"  # decoupling only: the EF is still given


class Flag(StrEnum):
    """Why a computed result may be less reliable (science.md §8)."""

    HILLY = "hilly"
    FEW_LAPS = "few_laps"
    TREADMILL = "treadmill"
    HR_MAX_UNKNOWN = "hr_max_unknown"
    GRADE_UNKNOWN = "grade_unknown"
    ABOVE_AEROBIC_CEILING = "above_aerobic_ceiling"


class DecouplingVerdict(StrEnum):
    """Reading of the decoupling (science.md §6), so that no client applies a threshold."""

    NEGATIVE = "negative"
    STABLE = "stable"
    DRIFT = "drift"


class Reliability(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass(frozen=True)
class RunLabel:
    """A label set on the run (science.md §3), with its family from the catalogue."""

    code: str
    family: LabelFamily


@dataclass(frozen=True)
class Segment:
    """The unit of calculation (science.md §1): one lap in ef-1."""

    lap_index: int  # the lap it comes from: lets the result name the laps of the portion
    start_utc: datetime
    end_utc: datetime
    duration_s: float  # timer time: pauses excluded
    distance_m: float
    avg_speed_mps: float | None
    avg_hr: float | None


@dataclass(frozen=True)
class Portion:
    """The steady, aerobic part of the run on which EF and decoupling are computed."""

    first_lap: int
    last_lap: int
    lap_count: int
    start_utc: datetime  # after the warm-up cut: may fall inside the first lap
    end_utc: datetime
    duration_s: float  # timer time: pauses excluded
    distance_m: float
    # Share of the first lap's timer time kept in the portion: below 1 when the warm-up
    # cut falls inside that lap, else 1. Lets a chart highlight that lap in proportion.
    first_lap_fraction: float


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
    # Speed and HR of the portion (not of the whole run), the two terms of the EF.
    # None when not analysable.
    avg_speed_mps: float | None
    avg_hr: float | None


@dataclass(frozen=True)
class EligibleRun:
    """The values of an analysable run, none of them None: what the EF series needs."""

    ef: float
    decoupling_pct: float | None  # None when the portion has a single lap
    decoupling_verdict: DecouplingVerdict | None  # None when decoupling_pct is None
    avg_pace_s_per_km: float  # of the portion, as avg_hr
    avg_hr: float
    portion: Portion
    reliability: Reliability


def eligible_run(analysis: RunAnalysis) -> EligibleRun:
    """The non-None values of an analysable run; ValueError for a run that is not."""
    portion = analysis.portion
    pace = None if portion is None else pace_s_per_km(portion.distance_m, portion.duration_s)
    if (
        analysis.ef is None
        or analysis.avg_hr is None
        or portion is None
        or pace is None
        or analysis.reliability is None
    ):
        raise ValueError("run is not analysable: it has no EF, HR, portion, pace or reliability")
    return EligibleRun(
        ef=analysis.ef,
        decoupling_pct=analysis.decoupling_pct,
        decoupling_verdict=analysis.decoupling_verdict,
        avg_pace_s_per_km=pace,
        avg_hr=analysis.avg_hr,
        portion=portion,
        reliability=analysis.reliability,
    )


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


# --- Heart rate ceiling and usable laps (science.md §2, §4) -------------------------------


def choose_hr_max(entered_bpm: int | None, watch_bpm: int | None) -> int | None:
    """The HR max entered by the user, else the one set in the watch on the day of the run."""
    return entered_bpm if entered_bpm is not None else watch_bpm


def aerobic_ceiling(hr_max: int | None, params: EfParameters) -> float | None:
    """Highest average HR of an aerobic lap, or None when HR max is unknown."""
    return None if hr_max is None else hr_max * params.aerobic_ceiling_fraction


def hr_above_ceiling_bpm(avg_hr: float, ceiling: float | None) -> float | None:
    """How far an average HR is above the aerobic ceiling (negative: below it), in bpm.

    None when the ceiling is unknown (no HR max).
    """
    return None if ceiling is None else avg_hr - ceiling


def is_usable(segment: Segment, ceiling: float | None) -> bool:
    """Has a speed and a HR, and the HR is at or below the ceiling (when there is one)."""
    if segment.avg_speed_mps is None or segment.avg_speed_mps <= 0 or segment.avg_hr is None:
        return False
    return ceiling is None or segment.avg_hr <= ceiling


# --- Steadiness and portion (science.md §4) ---------------------------------------------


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


# --- EF and decoupling (science.md §5, §6) ----------------------------------------------


def mean_speed_mps(segments: Sequence[Segment]) -> float:
    """Total distance / total timer time."""
    return sum(s.distance_m for s in segments) / _total_duration(segments)


def mean_hr(segments: Sequence[Segment]) -> float:
    """Average of the segment HRs, weighted by their duration."""
    return sum(_known(s.avg_hr) * s.duration_s for s in segments) / _total_duration(segments)


def efficiency_factor(segments: Sequence[Segment]) -> float:
    """Mean speed (m/min) / mean HR (bpm), i.e. metres per heartbeat."""
    return mean_speed_mps(segments) * 60 / mean_hr(segments)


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
    )


def split_at(segments: Sequence[Segment], at_s: float) -> tuple[list[Segment], list[Segment]]:
    """Split at `at_s` seconds of timer time; the segment containing it is shared by time.

    Used for the halves (science.md §6) and for the warm-up (§4, step 0).
    """
    before: list[Segment] = []
    after: list[Segment] = []
    elapsed = 0.0
    for segment in segments:
        if elapsed + segment.duration_s <= at_s:
            before.append(segment)
        elif elapsed >= at_s:
            after.append(segment)
        else:
            cut = (at_s - elapsed) / segment.duration_s
            before.append(_part(segment, 0.0, cut))
            after.append(_part(segment, cut, 1.0))
        elapsed += segment.duration_s
    return before, after


def remove_warmup(segments: Sequence[Segment], params: EfParameters) -> list[Segment]:
    """What follows the first `warmup_s` seconds of timer time; [] for a shorter run."""
    return split_at(segments, params.warmup_s)[1]


def split_halves(segments: Sequence[Segment]) -> tuple[list[Segment], list[Segment]]:
    """Split at the middle of the duration (not of the number of laps)."""
    return split_at(segments, _total_duration(segments) / 2)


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


# --- Grade (science.md §7) --------------------------------------------------------------


def mean_abs_grade_pct(
    gain_m: float | None, loss_m: float | None, distance_m: float
) -> float | None:
    """(Gain + loss) / distance × 100, on the whole run; None when the grade is unknown.

    Gain and loss are those corrected by Garmin, None without correction: never replaced
    by 0, which would look like a flat run.
    """
    if gain_m is None or loss_m is None or distance_m <= 0:
        return None
    return (gain_m + loss_m) / distance_m * 100


# --- Flags and reliability (science.md §8) ----------------------------------------------


def reliability(flags: Sequence[Flag]) -> Reliability:
    """No flag: high; one: medium; two or more: low."""
    if not flags:
        return Reliability.HIGH
    return Reliability.MEDIUM if len(flags) == 1 else Reliability.LOW


# --- Orchestration (science.md §4 to §8) -----------------------------------------------


def _portion(portion: Sequence[Segment], segments: Sequence[Segment]) -> Portion:
    """The portion as returned; `segments` (before the warm-up cut) give the first lap's
    full duration, hence the share of it that the portion keeps."""
    first = portion[0]
    whole_first = next(s for s in segments if s.lap_index == first.lap_index)
    return Portion(
        first_lap=first.lap_index,
        last_lap=portion[-1].lap_index,
        lap_count=len(portion),
        start_utc=first.start_utc,
        end_utc=portion[-1].end_utc,
        duration_s=_total_duration(portion),
        distance_m=sum(s.distance_m for s in portion),
        first_lap_fraction=first.duration_s / whole_first.duration_s,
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
        avg_speed_mps=None,
        avg_hr=None,
    )


def analyse_run(
    segments: Sequence[Segment],
    hr_max: int | None,
    sub_sport: str | None,
    grade_pct: float | None,
    params: EfParameters,
    labels: frozenset[RunLabel] = frozenset(),
) -> RunAnalysis:
    """EF and decoupling of one run, from its ordered segments (science.md §4 to §8).

    grade_pct: mean absolute grade of the whole run (mean_abs_grade_pct), None if unknown.
    """
    # 1. Warm-up removed: the portion is searched in what follows it.
    after_warmup = remove_warmup(segments, params)

    # 2. Labels, by family: a non-aerobic one always wins; an aerobic one skips the
    # ceiling check. Context labels change nothing here (treadmill adds a flag, step 8).
    families = {label.family for label in labels}
    if LabelFamily.NON_AEROBIC in families:
        return _not_analysable(Reason.EXCLUDED_BY_LABEL, None, params)
    skip_ceiling = LabelFamily.AEROBIC in families

    # 3. Aerobic ceiling. With an aerobic label it is not used to find the portion, only
    # to flag a portion above it (step 8).
    run_ceiling = aerobic_ceiling(hr_max, params)
    ceiling = None if skip_ceiling else run_ceiling

    # 4. Portion.
    portion = find_portion(after_warmup, ceiling, params)
    if not portion:
        return _not_analysable(Reason.NO_STEADY_PORTION, None, params)
    if _total_duration(portion) < params.min_portion_duration_s:
        return _not_analysable(Reason.TOO_SHORT, _portion(portion, segments), params)

    # 5. EF.
    ef = efficiency_factor(portion)

    # 6. Decoupling, with at least 2 laps.
    reasons: list[Reason] = []
    decoupling: float | None = None
    if len(portion) >= params.min_laps_for_decoupling:
        decoupling = decoupling_pct(*split_halves(portion))
    else:
        reasons.append(Reason.NOT_ENOUGH_LAPS)

    # 7. Grade: that of the whole run, received from the caller (grade_pct).

    # 8. Flags, in the order of science.md §8.
    portion_hr = mean_hr(portion)
    flags: list[Flag] = []
    if grade_pct is not None and grade_pct > params.hilly_grade_pct:
        flags.append(Flag.HILLY)
    if len(portion) < params.few_laps_below:
        flags.append(Flag.FEW_LAPS)
    if sub_sport == TREADMILL or any(label.code == TREADMILL for label in labels):
        flags.append(Flag.TREADMILL)
    if hr_max is None and not skip_ceiling:  # an aerobic label leaves nothing unchecked
        flags.append(Flag.HR_MAX_UNKNOWN)
    if grade_pct is None:
        flags.append(Flag.GRADE_UNKNOWN)
    if skip_ceiling and run_ceiling is not None and portion_hr > run_ceiling:
        flags.append(Flag.ABOVE_AEROBIC_CEILING)

    # 9. Result.
    return RunAnalysis(
        algorithm_version=params.algorithm_version,
        analysable=True,
        reasons=tuple(reasons),
        portion=_portion(portion, segments),
        ef=ef,
        decoupling_pct=decoupling,
        decoupling_verdict=decoupling_verdict(decoupling, params),
        flags=tuple(flags),
        reliability=reliability(flags),
        avg_speed_mps=mean_speed_mps(portion),
        avg_hr=portion_hr,
    )
