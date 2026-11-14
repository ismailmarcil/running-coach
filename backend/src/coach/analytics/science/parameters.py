"""Thresholds of the EF and decoupling analysis (science.md §13).

These values are part of the algorithm, not user settings: they are not read from the
configuration. Changing one changes the algorithm version.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class EfParameters:
    """All thresholds of one algorithm version, passed as an argument to the analysis."""

    algorithm_version: str = "ef-1"
    # Aerobic ceiling = this fraction of HR max (science.md §3).
    aerobic_ceiling_fraction: float = 0.75
    # Timer time removed at the start of the run before finding the portion: the warm-up
    # (science.md §5, step 0). The lap that contains this instant is cut in proportion.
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
    # Mean absolute grade of the whole run above this value (%): flag "hilly" (science.md §8).
    hilly_grade_pct: float = 2.0
    # Decoupling from 0 to below this value (%): verdict "stable"; at or above: "drift";
    # below 0: "negative" (science.md §7.2).
    good_decoupling_pct: float = 5.0
    # 4-week average (science.md §12.1): mean EF of the eligible runs over this many days,
    # the run itself included.
    trend_window_days: int = 4 * 7
    # Fewer eligible runs in the window: no average for that run (a gap in the line).
    min_runs_in_window: int = 3
    # Overall trend (science.md §12.2): with fewer eligible runs in the period, or fewer
    # days between the first and the last, no Theil-Sen line and no change in %.
    min_runs_for_trend: int = 5
    min_trend_span_days: int = 14


DEFAULT_PARAMETERS = EfParameters()
