// Highlight of a range of a chart's x axis (design.md §7.1): a tinted band behind the
// series, and a dashed vertical line with a short label on top of them. Generic: receives
// positions already computed by the chart, in SVG units, and knows nothing about runs.
// Two parts because they sit on two layers: RangeBand is drawn before the series,
// RangeMarker after. Both fade in and out (150 ms) instead of appearing at once.

type FadeProps = {
  /** false: drawn but transparent, so showing it only changes the opacity. */
  visible: boolean;
};

function fadeClass(visible: boolean): string {
  return `transition-opacity duration-150 ${visible ? "opacity-100" : "opacity-0"}`;
}

type RangeBandProps = FadeProps & {
  x: number;
  width: number;
  top: number;
  bottom: number;
};

/** Tinted band from x to x + width (accent at 10 %, 0.5 px accent border, 6 px corners). */
export function RangeBand({ x, width, top, bottom, visible }: RangeBandProps) {
  return (
    <rect
      x={x}
      y={top}
      width={width}
      height={bottom - top}
      rx={6}
      strokeWidth={0.5}
      className={`fill-accent/10 stroke-accent ${fadeClass(visible)}`}
      aria-hidden
    />
  );
}

type RangeMarkerProps = FadeProps & {
  x: number;
  top: number;
  bottom: number;
  /** Short text above the line, already translated ("½"). */
  label: string;
};

/** Dashed vertical line at x, from top to bottom, with its label at the top. */
export function RangeMarker({ x, top, bottom, label, visible }: RangeMarkerProps) {
  return (
    <g className={fadeClass(visible)} aria-hidden>
      <line
        x1={x}
        x2={x}
        y1={top}
        y2={bottom}
        strokeWidth={1}
        strokeDasharray="4 4"
        className="stroke-accent"
      />
      <text x={x} y={top + 8} textAnchor="middle" className="fill-accent text-[10px]">
        {label}
      </text>
    </g>
  );
}
