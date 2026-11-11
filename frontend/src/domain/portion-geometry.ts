// Where the analysed portion of a run sits on the laps chart (design.md §7.1): which lap
// slots to highlight, and where the middle of the portion falls in time (the dashed "½"
// line, where the decoupling splits the portion). A position for display, like a scale:
// the portion itself and the lap boundaries come from the API.
// Pure: the input types are described here, so domain/ imports nothing from the project.

/** The fields of an API lap this module reads (the API type has more; it fits). */
export type LapSpanLike = {
  index: number; // lap number, 1-based, as shown under the chart
  start_duration_s: number; // timer time at the start of the lap, from the start of the run
  end_duration_s: number;
};

/** The fields of the API portion this module reads. */
export type PortionLike = {
  first_lap: number; // lap numbers, both included (same numbering as LapSpanLike.index)
  last_lap: number;
};

/** Positions on the chart's lap axis, in lap slots (slot k = the k-th lap drawn, 0-based). */
export type PortionGeometry = {
  firstSlot: number;
  lastSlot: number;
  /**
   * Middle of the portion in time, as slot + fraction of that slot: 1.5 = halfway through
   * the 2nd lap drawn. The chart multiplies it by the width of a slot.
   */
  middle: number;
};

/**
 * Slots of the portion's first and last laps, and its middle in time, or null when a lap of
 * the portion is not in `laps` (nothing to draw: the chart stays as it is).
 * Laps are found by their number, not by their position: the chart also draws laps that
 * the analysis drops (0 m), so positions and numbers can differ.
 */
export function portionGeometry(
  portion: PortionLike,
  laps: readonly LapSpanLike[],
): PortionGeometry | null {
  const firstSlot = laps.findIndex((lap) => lap.index === portion.first_lap);
  const lastSlot = laps.findIndex((lap) => lap.index === portion.last_lap);
  if (firstSlot === -1 || lastSlot === -1 || lastSlot < firstSlot) {
    return null;
  }

  const start = laps[firstSlot].start_duration_s;
  const end = laps[lastSlot].end_duration_s;
  const middleTime = (start + end) / 2;

  // The lap that contains the middle: the first one of the portion that ends after it.
  let slot = firstSlot;
  while (slot < lastSlot && laps[slot].end_duration_s <= middleTime) {
    slot += 1;
  }
  const lap = laps[slot];
  const lapDuration = lap.end_duration_s - lap.start_duration_s;
  const fraction = lapDuration > 0 ? (middleTime - lap.start_duration_s) / lapDuration : 0;

  return { firstSlot, lastSlot, middle: slot + fraction };
}
