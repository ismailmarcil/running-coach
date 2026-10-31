// Which point of a chart is hovered. Shared by every chart (weekly totals now, laps later).
// Only the index is kept: the chart computes the tooltip position from it, with its scales.

import { useState } from "react";

export type ChartHover = {
  /** Index of the hovered point, or null when the pointer is elsewhere. */
  hovered: number | null;
  show: (index: number) => void;
  hide: () => void;
};

export function useChartHover(): ChartHover {
  const [hovered, setHovered] = useState<number | null>(null);
  return { hovered, show: setHovered, hide: () => setHovered(null) };
}
