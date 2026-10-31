// Frame of a line chart (design.md §5): SVG, horizontal grid with the y axis labels on the
// left, labels under the x axis. Generic: receives already formatted labels and draws the
// series given as children. No axis line on x, no fill: only the grid.

import type { ReactNode } from "react";

import { scaleX, scaleY } from "@/domain/chart-scale";

/** Drawing area in SVG units: the chart is scaled to the card's width (viewBox). */
export const PLOT = { width: 640, height: 220, left: 44, right: 628, top: 10, bottom: 188 } as const;

export type AxisLabel = {
  /** y axis: the graduation value; x axis: the index of the point under which it goes. */
  at: number;
  label: string;
};

type ChartFrameProps = {
  /** Value at the top of the y axis (from niceScale). */
  max: number;
  yLabels: AxisLabel[];
  /** Number of points of the series: places the x labels like the points. */
  pointCount: number;
  xLabels: AxisLabel[];
  /** Accessible name of the chart. */
  label: string;
  /** The series, drawn over the grid. */
  children: ReactNode;
};

export function ChartFrame({ max, yLabels, pointCount, xLabels, label, children }: ChartFrameProps) {
  return (
    <svg viewBox={`0 0 ${PLOT.width} ${PLOT.height}`} role="img" aria-label={label} className="w-full">
      {yLabels.map(({ at, label: text }) => {
        const y = scaleY(at, max, PLOT.top, PLOT.bottom);
        return (
          <g key={at}>
            <line x1={PLOT.left} x2={PLOT.right} y1={y} y2={y} strokeWidth={0.5} className="stroke-line" />
            <text x={PLOT.left - 8} y={y + 4} textAnchor="end" className="fill-muted text-[11px]">
              {text}
            </text>
          </g>
        );
      })}
      {xLabels.map(({ at, label: text }) => (
        <text
          key={at}
          x={scaleX(at, pointCount, PLOT.left, PLOT.right)}
          y={PLOT.bottom + 20}
          textAnchor="middle"
          className="fill-muted text-[11px]"
        >
          {text}
        </text>
      ))}
      {children}
    </svg>
  );
}
