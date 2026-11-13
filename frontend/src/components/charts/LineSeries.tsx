// Line through points already placed by the chart (design.md §5 and §7). Generic: draws,
// computes no position; the parent places the points with domain/chart-scale.ts.
// Styles: "accent" (weekly totals), "text" (avg HR), "secondary" (EF 4-week average, neutral
// under the accent points), "muted" (max HR, EF overall trend: light and dashed).

export type Point = { x: number; y: number };

type LineStyle = "accent" | "text" | "secondary" | "muted";

const LINE: Record<LineStyle, { className: string; width: number; dash?: string }> = {
  accent: { className: "stroke-accent", width: 1.75 },
  text: { className: "stroke-text", width: 1.5 },
  secondary: { className: "stroke-secondary", width: 1.75 },
  muted: { className: "stroke-muted", width: 1, dash: "3 4" },
};

/** Radius of the hollow points, for the styles that have them. */
const MARKER_RADIUS: Record<LineStyle, number> = { accent: 4, text: 3, secondary: 0, muted: 0 };

type LineSeriesProps = {
  points: Point[];
  lineStyle: LineStyle;
  /** Hollow point on each value (not for "muted"). */
  markers?: boolean;
  /** Index of the point drawn filled and larger (the current week), or null. */
  emphasized?: number | null;
  /** Hover on the points: only when the line carries the tooltip (weekly totals). */
  onPointEnter?: (index: number) => void;
  onPointLeave?: () => void;
};

export function LineSeries({
  points,
  lineStyle,
  markers = false,
  emphasized = null,
  onPointEnter,
  onPointLeave,
}: LineSeriesProps) {
  const line = LINE[lineStyle];
  return (
    <g>
      <polyline
        points={points.map(({ x, y }) => `${x},${y}`).join(" ")}
        fill="none"
        strokeWidth={line.width}
        strokeDasharray={line.dash}
        className={line.className}
      />
      {markers &&
        points.map(({ x, y }, index) => {
          const isEmphasized = index === emphasized;
          return (
            // Points never move or reorder for given values: the index is a stable key.
            <g
              key={index}
              onPointerEnter={onPointEnter && (() => onPointEnter(index))}
              onPointerLeave={onPointLeave}
            >
              <circle
                cx={x}
                cy={y}
                r={isEmphasized ? MARKER_RADIUS[lineStyle] + 1.5 : MARKER_RADIUS[lineStyle]}
                strokeWidth={line.width}
                className={isEmphasized ? `fill-accent ${line.className}` : `fill-card ${line.className}`}
              />
              {/* Invisible larger circle: a 4-unit point is too small to hover or tap. */}
              {onPointEnter && <circle cx={x} cy={y} r={12} fill="transparent" />}
            </g>
          );
        })}
    </g>
  );
}
