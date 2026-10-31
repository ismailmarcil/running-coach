// Floating bubble above a point of a chart (design.md §5). Generic: shows any content at a
// position given in percent of its container, which must be `relative`.

import type { ReactNode } from "react";

type TooltipProps = {
  /** Horizontal position of the point, in % of the container's width (0 = left edge). */
  x: number;
  /** Vertical position of the point, in % of the container's height (0 = top edge). */
  y: number;
  children: ReactNode;
};

export function Tooltip({ x, y, children }: TooltipProps) {
  // Centered above the point, except near an edge: aligned on the point so it stays inside.
  const shiftX = x < 20 ? "0%" : x > 80 ? "-100%" : "-50%";
  return (
    <div
      role="tooltip"
      // Dynamic position: inline style, Tailwind classes are fixed at build time.
      style={{ left: `${x}%`, top: `${y}%`, transform: `translate(${shiftX}, calc(-100% - 10px))` }}
      className="pointer-events-none absolute z-10 rounded-lg border-[0.5px] border-line bg-card px-2.5 py-1.5 text-xs whitespace-nowrap shadow-card"
    >
      {children}
    </div>
  );
}
