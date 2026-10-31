// Line with one point per value (design.md §5): accent line without fill, hollow points,
// one emphasized point (filled, larger). Generic: values, not weeks. Drawn inside ChartFrame.

import { PLOT } from "@/components/charts/ChartFrame";
import { scaleX, scaleY } from "@/domain/chart-scale";

/** Position of point `index` in the SVG: also used to place the tooltip over it. */
export function pointAt(index: number, values: number[], max: number): { x: number; y: number } {
  return {
    x: scaleX(index, values.length, PLOT.left, PLOT.right),
    y: scaleY(values[index], max, PLOT.top, PLOT.bottom),
  };
}

type LineSeriesProps = {
  values: number[];
  /** Value at the top of the y axis, the same as the frame's. */
  max: number;
  /** Index of the point drawn filled and larger (the current week), or null. */
  emphasized: number | null;
  onPointEnter: (index: number) => void;
  onPointLeave: () => void;
};

export function LineSeries({ values, max, emphasized, onPointEnter, onPointLeave }: LineSeriesProps) {
  const points = values.map((_, index) => pointAt(index, values, max));
  return (
    <g>
      <polyline
        points={points.map(({ x, y }) => `${x},${y}`).join(" ")}
        fill="none"
        strokeWidth={1.75}
        className="stroke-accent"
      />
      {points.map(({ x, y }, index) => {
        const isEmphasized = index === emphasized;
        return (
          // Points never move or reorder for given values: the index is a stable key.
          <g key={index} onPointerEnter={() => onPointEnter(index)} onPointerLeave={onPointLeave}>
            <circle
              cx={x}
              cy={y}
              r={isEmphasized ? 5.5 : 4}
              strokeWidth={1.75}
              className={isEmphasized ? "fill-accent stroke-accent" : "fill-card stroke-accent"}
            />
            {/* Invisible larger circle: a 4-unit point is too small to hover or tap. */}
            <circle cx={x} cy={y} r={12} fill="transparent" />
          </g>
        );
      })}
    </g>
  );
}
