// Scales shared by every chart (weekly totals, laps): round graduations and
// value -> position in an SVG. Pure and generic: knows nothing about runs or weeks.

/** Round step sizes, in increasing order: 0.5, 1, 2, 5, 10, 20, 50... */
const STEPS = [0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000];

/** Round step sizes for durations in seconds, shown as m:ss (pace axis): 0:05, 0:10, 0:15... */
export const CLOCK_STEPS = [5, 10, 15, 20, 30, 60, 120, 300, 600];

/** Round step sizes for small values around 1, shown with 2 decimals (EF axis): 0.01, 0.02... */
export const FINE_STEPS = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1];

/** Gaps between two labels of a date axis, in days: 1 day, 2 days, 1 week, 2 weeks... */
const DAY_STEPS = [1, 2, 7, 14, 28, 56, 91, 182, 364];

const MS_PER_DAY = 24 * 60 * 60 * 1000;

/** Y axis from 0 to `max`, graduated every `step`. */
export type AxisScale = {
  max: number;
  ticks: number[];
};

/** Y axis from `min` to `max` (not from 0), graduated every `step`. */
export type RangeScale = {
  min: number;
  max: number;
  ticks: number[];
};

/**
 * About 5 round graduations from 0 to just above `maxValue` (design.md §5).
 * `minStep` = 1 for counts, so that an axis of runs never shows 0.5.
 */
export function niceScale(maxValue: number, minStep = 0.5): AxisScale {
  const { max, ticks } = niceRange(0, maxValue, STEPS.filter((step) => step >= minStep));
  return { max, ticks };
}

/**
 * About 5 round graduations from just below `minValue` to just above `maxValue`
 * (design.md §7: pace and heart-rate axes, which do not start at 0).
 */
export function niceRange(minValue: number, maxValue: number, steps = STEPS): RangeScale {
  const step =
    steps.find((candidate) => candidate >= (maxValue - minValue) / 5) ?? steps[steps.length - 1];
  const min = Math.floor(minValue / step) * step;
  // At least one step: equal values (one lap, an all-zero series) still get an axis.
  const max = Math.max(min + step, Math.ceil(maxValue / step) * step);
  const count = Math.round((max - min) / step);
  const ticks = Array.from({ length: count + 1 }, (_, k) => min + k * step);
  return { min, max, ticks };
}

/**
 * Fixed-step axis around some values, with a margin: from the multiple of `step` at or below
 * (smallest - margin) to the one at or above (largest + margin), graduated every `step`.
 * Pace axis of the heart-rate band chart: margin 10 s, step 30 s, [422, 450] -> 390 to 480.
 * The margin keeps every value off the axis ends, so `min` < `max` even for a single value.
 * `values` must not be empty.
 */
export function paddedRange(values: readonly number[], margin: number, step: number): RangeScale {
  const min = Math.floor((Math.min(...values) - margin) / step) * step;
  const max = Math.ceil((Math.max(...values) + margin) / step) * step;
  const count = Math.round((max - min) / step);
  const ticks = Array.from({ length: count + 1 }, (_, k) => min + k * step);
  return { min, max, ticks };
}

/**
 * Like niceRange, but `max` is always strictly above `maxValue` (one more step if needed).
 * For bars that start at `max` (inverted pace axis): the slowest one never has a zero height.
 */
export function niceRangeAbove(minValue: number, maxValue: number, steps = STEPS): RangeScale {
  const scale = niceRange(minValue, maxValue, steps);
  if (scale.max > maxValue) {
    return scale;
  }
  const step = scale.ticks[1] - scale.ticks[0];
  return { ...scale, max: scale.max + step, ticks: [...scale.ticks, scale.max + step] };
}

/**
 * Second axis aligned on the first one's grid: exactly `tickCount` round graduations, so each
 * grid line gets a label on both sides (laps chart: heart rate on the pace grid).
 * Takes the smallest step that covers [minValue, maxValue], with `min` strictly below
 * `minValue`: the lowest value never sits on the bottom line, where it would read as 0.
 */
export function alignedRange(
  minValue: number,
  maxValue: number,
  tickCount: number,
  minStep = 0.5,
): RangeScale {
  const steps = STEPS.filter((step) => step >= minStep);
  const intervals = tickCount - 1;
  const bottomFor = (step: number) => {
    const min = Math.floor(minValue / step) * step;
    return min === minValue ? min - step : min;
  };
  const step =
    steps.find((candidate) => bottomFor(candidate) + intervals * candidate >= maxValue) ??
    steps[steps.length - 1];
  const min = bottomFor(step);
  const ticks = Array.from({ length: tickCount }, (_, k) => min + k * step);
  return { min, max: min + intervals * step, ticks };
}

/** Value of [0, max] -> y coordinate between `bottom` (0) and `top` (max): SVG y grows downward. */
export function scaleY(value: number, max: number, top: number, bottom: number): number {
  return scaleYBetween(value, 0, max, top, bottom);
}

/**
 * Value -> y coordinate: `atBottom` is drawn at `bottom`, `atTop` at `top`.
 * An inverted axis just swaps them: (pace, slowest, fastest, ...) puts the fastest pace on top.
 */
export function scaleYBetween(
  value: number,
  atBottom: number,
  atTop: number,
  top: number,
  bottom: number,
): number {
  return bottom - ((value - atBottom) / (atTop - atBottom)) * (bottom - top);
}

/** Item `index` of `count`, spread evenly between `left` and `right` (one item: centered). */
export function scaleX(index: number, count: number, left: number, right: number): number {
  if (count === 1) {
    return (left + right) / 2;
  }
  return left + (index * (right - left)) / (count - 1);
}

/**
 * Calendar date -> x coordinate, on an axis that runs from `from` (at `left`) to `to` (at
 * `right`), all as "YYYY-MM-DD". Unlike scaleX, the position follows the real date: two
 * items one week apart are twice as far as two items 3.5 days apart. `from` = `to`: centered.
 */
export function scaleXByDate(
  date: string,
  from: string,
  to: string,
  left: number,
  right: number,
): number {
  const span = dayNumber(to) - dayNumber(from);
  if (span === 0) {
    return (left + right) / 2;
  }
  return left + ((dayNumber(date) - dayNumber(from)) / span) * (right - left);
}

/**
 * Dates to label under a date axis from `from` to `to`: `from`, then every n days, n being
 * the smallest gap of DAY_STEPS (1 day, 2 days, 1 week, 2 weeks...) that gives at most
 * `maxCount` labels. The chart derives `maxCount` from its width in px.
 */
export function dateTicks(from: string, to: string, maxCount: number): string[] {
  const start = dayNumber(from);
  const span = dayNumber(to) - start;
  const step =
    DAY_STEPS.find((candidate) => Math.floor(span / candidate) + 1 <= maxCount) ??
    DAY_STEPS[DAY_STEPS.length - 1];
  const count = Math.floor(span / step) + 1;
  return Array.from({ length: count }, (_, k) => isoDate(start + k * step));
}

/**
 * Consecutive non-null values, as separate runs: [a, b, null, c, null, null, d, e] ->
 * [[a, b], [c], [d, e]]. One line per run: a line drawn through them would cross the gaps
 * (where the API gives no value) as if there were values.
 */
export function splitAtNulls<T>(values: readonly (T | null)[]): T[][] {
  const runs: T[][] = [];
  let current: T[] = [];
  for (const value of values) {
    if (value === null) {
      if (current.length > 0) runs.push(current);
      current = [];
    } else {
      current.push(value);
    }
  }
  if (current.length > 0) runs.push(current);
  return runs;
}

/**
 * "YYYY-MM-DD" -> number of days since 1970-01-01. Read as a UTC date on purpose: no time
 * zone, no daylight saving change, so two dates always differ by a whole number of days.
 */
function dayNumber(isoDate: string): number {
  const [year, month, day] = isoDate.split("-").map(Number);
  return Date.UTC(year, month - 1, day) / MS_PER_DAY;
}

/** The inverse of dayNumber: days since 1970-01-01 -> "YYYY-MM-DD". */
function isoDate(dayNumber: number): string {
  return new Date(dayNumber * MS_PER_DAY).toISOString().slice(0, 10);
}
