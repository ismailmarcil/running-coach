// Vertical bars already placed by the chart (design.md §7: pace of each lap). Generic: draws,
// computes no position; the parent places the bars with domain/chart-scale.ts.

export type Bar = { x: number; y: number; width: number; height: number };

type BarSeriesProps = {
  bars: Bar[];
};

export function BarSeries({ bars }: BarSeriesProps) {
  return (
    <g>
      {bars.map(({ x, y, width, height }, index) => (
        // Bars never move or reorder for given values: the index is a stable key.
        <rect key={index} x={x} y={y} width={width} height={height} rx={3} className="fill-accent" />
      ))}
    </g>
  );
}
