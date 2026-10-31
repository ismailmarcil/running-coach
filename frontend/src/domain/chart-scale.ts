// Scales shared by every chart (weekly totals now, laps later): round graduations and
// value -> position in an SVG. Pure and generic: knows nothing about runs or weeks.

/** Round step sizes, in increasing order: 0.5, 1, 2, 5, 10, 20, 50... */
const STEPS = [0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000];

/** Y axis from 0 to `max`, graduated every `step`. */
export type AxisScale = {
  max: number;
  ticks: number[];
};

/**
 * About 5 round graduations from 0 to just above `maxValue` (design.md §5).
 * `minStep` = 1 for counts, so that an axis of runs never shows 0.5.
 */
export function niceScale(maxValue: number, minStep = 0.5): AxisScale {
  const steps = STEPS.filter((step) => step >= minStep);
  const step = steps.find((candidate) => candidate >= maxValue / 5) ?? steps[steps.length - 1];
  // At least one step: an all-zero series (no run) still gets an axis.
  const max = Math.max(step, Math.ceil(maxValue / step) * step);
  const count = Math.round(max / step);
  const ticks = Array.from({ length: count + 1 }, (_, k) => k * step);
  return { max, ticks };
}

/** Value of [0, max] -> y coordinate between `bottom` (0) and `top` (max): SVG y grows downward. */
export function scaleY(value: number, max: number, top: number, bottom: number): number {
  return bottom - (value / max) * (bottom - top);
}

/** Item `index` of `count`, spread evenly between `left` and `right` (one item: centered). */
export function scaleX(index: number, count: number, left: number, right: number): number {
  if (count === 1) {
    return (left + right) / 2;
  }
  return left + (index * (right - left)) / (count - 1);
}
