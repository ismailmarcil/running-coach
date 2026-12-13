// Heart-rate band chart (Progress page, design.md §8): the bounds of a band as the
// component writes them, "75–80 %", "< 50 %", "≥ 100 %" (and the same in bpm).
// Pure: no React, no fetch, no project import. The component translates the result.

/**
 * The bounds of a band, given by the API in % of HR max or in bpm, a null bound being an
 * open end: a closed range, an open band below the lowest bound, or one above the highest.
 */
export type BandBounds =
  | { kind: "range"; from: number; to: number } // "75–80 %"
  | { kind: "below"; to: number } // "< 50 %"
  | { kind: "above"; from: number }; // "≥ 100 %"

/**
 * (75, 80) -> range, (null, 50) -> below, (100, null) -> above. Both null (no bound at all:
 * bpm without HR max, which the API never lists with a band) -> null, nothing to write.
 */
export function bandBounds(start: number | null, end: number | null): BandBounds | null {
  if (start !== null && end !== null) {
    return { kind: "range", from: start, to: end };
  }
  if (end !== null) {
    return { kind: "below", to: end };
  }
  if (start !== null) {
    return { kind: "above", from: start };
  }
  return null;
}
