"""Thresholds of the analyses: one class per metric, each with its own algorithm version.

EF and decoupling: `EfParameters` (science.md §10). Speed by heart-rate band:
`SpeedByHrBandParameters` (science.md §14).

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


@dataclass(frozen=True)
class SpeedByHrBandParameters:
    """All thresholds of the speed by heart-rate band (science.md §14)."""

    algorithm_version: str = "speed-by-hr-band-1"
    # A run's points are cut where two consecutive points are more than this apart:
    # nothing is interpolated across a cut (§14, step 1).
    max_point_gap_s: float = 30.0
    # A slice ends at the first point at least this long after its start (§14, step 2).
    slice_s: float = 60.0
    # Slices starting within this much timer time are left out: the warm-up (§14, step 2).
    warmup_s: float = 10 * 60
    # A slice stays in the stretch while its speed is within this fraction of the mean
    # speed of the slices already in it (a ratio, not a percentage; §14, step 3).
    max_speed_deviation: float = 0.05
    # Shorter stretches are dropped; the first slice counts in the duration (§14, step 3).
    min_stretch_s: float = 4 * 60
    # Slices left out at the start of every kept stretch (§14, step 4).
    slices_removed_at_stretch_start: int = 1
    # Bands, in points of % of HRmax (§14, step 5): [lowest, lowest + width), ...,
    # [highest - width, highest], the last one closed at 100 % exactly; plus one open
    # band below the lowest bound and one above the highest.
    band_width_pct: int = 5
    lowest_band_pct: int = 50
    highest_band_pct: int = 100
    # Bands with fewer runs: no mean and no quartiles, status "not_enough_runs" (§14, step 7).
    min_runs_per_band: int = 6


DEFAULT_SPEED_BY_HR_BAND_PARAMETERS = SpeedByHrBandParameters()
