// Vertical intervals with a central value, already placed by the chart (design.md §8, heart-rate
// band chart): for each item a thin vertical line between its two ends, a short horizontal cap
// at each end, and a filled dot on the central value. Generic: draws, computes no position and
// knows nothing about runs or paces; the parent places the items with domain/chart-scale.ts.
// Nothing joins one item to the next. No interaction here: the parent lays its own hover areas.

/** One item, in px: its x, the y of its two ends (in any order) and the y of its dot. */
export type RangeItem = {
  x: number;
  yLow: number;
  yHigh: number;
  yMean: number;
};

/** Width of the line and caps, half width of a cap, radius of the dot, width of its ring. */
const STROKE_WIDTH = 1.25;
const CAP_HALF_WIDTH = 3.5;
const DOT_RADIUS = 5;
const RING_WIDTH = 2;

type RangeSeriesProps = {
  items: RangeItem[];
};

export function RangeSeries({ items }: RangeSeriesProps) {
  return (
    // One stroke style for every line of the series, set once on the group.
    <g strokeWidth={STROKE_WIDTH} strokeLinecap="round" className="stroke-accent">
      {items.map(({ x, yLow, yHigh, yMean }, index) => (
        // Items never move or reorder for given values: the index is a stable key.
        <g key={index}>
          <line x1={x} x2={x} y1={yLow} y2={yHigh} />
          <line x1={x - CAP_HALF_WIDTH} x2={x + CAP_HALF_WIDTH} y1={yLow} y2={yLow} />
          <line x1={x - CAP_HALF_WIDTH} x2={x + CAP_HALF_WIDTH} y1={yHigh} y2={yHigh} />
          {/* The ring in the card's colour sets the dot apart from the line under it. */}
          <circle
            cx={x}
            cy={yMean}
            r={DOT_RADIUS}
            strokeWidth={RING_WIDTH}
            className="fill-accent stroke-card"
          />
        </g>
      ))}
    </g>
  );
}
