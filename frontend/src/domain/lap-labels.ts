// Lap numbers under the laps chart (design.md §7): when they no longer fit, only one in k
// is shown, always the first. Pure: the chart passes the width it measured.

/** Room needed by one lap number, in px. */
const LABEL_SPACING_PX = 40;

/** Possible values of k: every lap, then one in 2, 5 or 10. */
const LABEL_STEPS = [1, 2, 5, 10];

/** k such that the shown numbers are at least LABEL_SPACING_PX apart (10 at most). */
export function lapLabelStep(lapCount: number, plotWidth: number): number {
  const needed = (LABEL_SPACING_PX * lapCount) / plotWidth;
  return LABEL_STEPS.find((step) => step >= needed) ?? LABEL_STEPS[LABEL_STEPS.length - 1];
}

/** Lap 1, then the multiples of `step`: 1, 2, 4, 6... (k = 2), 1, 5, 10... (k = 5). */
export function showsLapLabel(lapNumber: number, step: number): boolean {
  return lapNumber === 1 || lapNumber % step === 0;
}
