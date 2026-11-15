"""Thresholds of the EF and decoupling analysis (science.md §10).

These values are part of the algorithm, not user settings: they are not read from the
configuration. Changing one changes the algorithm version.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class EfParameters:
    """All thresholds of one algorithm version, passed as an argument to the analysis."""

    algorithm_version: str = "ef-1"
    # Aerobic ceiling = this fraction of HR max (science.md §2).
    aerobic_ceiling_fraction: float = 0.75
    # Timer time removed at the start of the run before finding the portion: the warm-up
    # (science.md §4, step 0). The lap that contains this instant is cut in proportion.
    warmup_s: float = 10 * 60
    # A sequence of laps is steady when the time-weighted coefficient of variation of
    # their speeds (std / mean, a ratio, not a percentage) is at or below this value.
    max_speed_cv: float = 0.05
    # Shorter portions give reason "too_short".
    min_portion_duration_s: float = 20 * 60
    # Fewer laps in the portion: no decoupling, reason "not_enough_laps".
    min_laps_for_decoupling: int = 2
    # Fewer laps in the portion: flag "few_laps".
    few_laps_below: int = 4
    # Mean absolute grade of the whole run above this value (%): flag "hilly" (science.md §7).
    hilly_grade_pct: float = 2.0
    # Decoupling from 0 to below this value (%): verdict "stable"; at or above: "drift";
    # below 0: "negative" (science.md §6).
    good_decoupling_pct: float = 5.0
    # 4-week average (science.md §9): mean EF of the eligible runs over this many days,
    # the run itself included.
    trend_window_days: int = 4 * 7
    # Fewer eligible runs in the window: no average for that run (a gap in the line).
    min_runs_in_window: int = 3
    # Overall trend (science.md §9): with fewer eligible runs in the period, or fewer
    # days between the first and the last, no Theil-Sen line and no change in %.
    min_runs_for_trend: int = 5
    min_trend_span_days: int = 14
    # Confidence interval of the Theil-Sen slope and verdict (Sen 1968, science.md §9):
    # quantile of the normal distribution for a two-sided 95 % interval.
    trend_confidence_z: float = 1.96


DEFAULT_PARAMETERS = EfParameters()
