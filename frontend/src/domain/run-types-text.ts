// Text of the labels of one run on the Activity page (F10, design.md §7):
// "Race pace, Track", or past 3 labels "Easy, Long, Trail and 2 more".
// Pure: no React, no fetch, no project import.

/** Labels named before the rest is only counted. */
const MAX_SHOWN = 3;

/** The labels to name, and how many more there are (0: none, no "and n more"). */
export type RunTypesText = {
  shown: string[];
  more: number;
};

/** `labels` in display order (as the API sends them); the first 3 are named, the rest counted. */
export function runTypesText(labels: readonly string[]): RunTypesText {
  return { shown: labels.slice(0, MAX_SHOWN), more: Math.max(0, labels.length - MAX_SHOWN) };
}
