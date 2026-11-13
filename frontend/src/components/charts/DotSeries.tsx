// Filled points, without a line, already placed by the chart (EF of each run). Generic:
// draws and reports what the user does on a point; the parent decides what that means.
// No "use client" here, as CheckMenu: it takes function props, so only a client component
// renders it, and it runs in the browser as part of that component.
//
// The pointer type matters: a mouse hovers then clicks, a finger can only tap. The parent
// gets `onPointEnter`/`onPointLeave` for the mouse only, and `onPointActivate` with the
// pointer type for a click or a tap ("touch" covers pen too). Keyboard: a point takes the
// focus with Tab (reported as a hover) and Enter activates it (as a mouse click).
// Losing the focus is reported as a leave: a tap elsewhere in the page hides the tooltip.

import { useRef, type PointerEvent } from "react";

import type { Point } from "@/components/charts/LineSeries";

/** Radius of a point, of the emphasized one, and of the invisible area around it. */
const RADIUS = 4;
const EMPHASIZED_RADIUS = 5.5;
const HIT_RADIUS = 11; // a 4 px point is too small to tap

export type ActivatePointer = "mouse" | "touch";

type DotSeriesProps = {
  points: Point[];
  /** Index of the point drawn larger (the one whose tooltip is shown), or null. */
  emphasized?: number | null;
  /** Accessible name of each point (date and value), read by screen readers. */
  pointLabel: (index: number) => string;
  onPointEnter: (index: number) => void;
  onPointLeave: () => void;
  onPointActivate: (index: number, pointer: ActivatePointer) => void;
};

export function DotSeries({
  points,
  emphasized = null,
  pointLabel,
  onPointEnter,
  onPointLeave,
  onPointActivate,
}: DotSeriesProps) {
  // Type of the last pointer pressed on a point: the click that follows is a mouse click or
  // a tap. A ref, not a state: it changes nothing on screen, so no new render.
  const lastPointer = useRef<ActivatePointer>("mouse");
  const mouseOnly = (action: () => void) => (event: PointerEvent) => {
    if (event.pointerType === "mouse") action();
  };

  return (
    <g>
      {points.map(({ x, y }, index) => (
        // Points never move or reorder for given values: the index is a stable key.
        <g key={index}>
          <circle
            cx={x}
            cy={y}
            r={index === emphasized ? EMPHASIZED_RADIUS : RADIUS}
            className="fill-accent"
          />
          <circle
            cx={x}
            cy={y}
            r={HIT_RADIUS}
            fill="transparent"
            role="button"
            tabIndex={0}
            aria-label={pointLabel(index)}
            className="cursor-pointer outline-none"
            onPointerEnter={mouseOnly(() => onPointEnter(index))}
            onPointerLeave={mouseOnly(onPointLeave)}
            onPointerDown={(event) => {
              lastPointer.current = event.pointerType === "mouse" ? "mouse" : "touch";
            }}
            onClick={() => onPointActivate(index, lastPointer.current)}
            // A tap also gives the focus, before its click: only a keyboard focus (the
            // browser then matches :focus-visible) counts as a hover, else the first tap
            // would show the tooltip and its own click would open the run at once.
            onFocus={(event) => {
              if (event.currentTarget.matches(":focus-visible")) onPointEnter(index);
            }}
            // Leaving the point by Tab, or tapping elsewhere in the page, hides the tooltip.
            onBlur={onPointLeave}
            onKeyDown={(event) => {
              if (event.key === "Enter") onPointActivate(index, "mouse");
            }}
          />
        </g>
      ))}
    </g>
  );
}
