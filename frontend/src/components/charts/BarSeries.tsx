// Vertical bars already placed by the chart (design.md §7: pace of each lap). Generic: draws,
// computes no position; the parent places the bars with domain/chart-scale.ts.

export type Bar = {
  x: number;
  y: number;
  width: number;
  height: number;
  /** Drawn at 30 % opacity, with a short fade (design.md §7.1: laps outside a highlight). */
  dimmed?: boolean;
};

type BarSeriesProps = {
  bars: Bar[];
};

export function BarSeries({ bars }: BarSeriesProps) {
  return (
    <g>
      {bars.map(({ x, y, width, height, dimmed = false }, index) => (
        // Bars never move or reorder for given values: the index is a stable key.
        <rect
          key={index}
          x={x}
          y={y}
          width={width}
          height={height}
          rx={3}
          className={`fill-accent transition-opacity duration-150 ${dimmed ? "opacity-30" : ""}`}
        />
      ))}
    </g>
  );
}
