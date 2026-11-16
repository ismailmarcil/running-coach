"use client"; // client component: it writes to its SVG at each frame, in the browser

import { useImperativeHandle, useRef, type Ref } from "react";

import {
  blobPoints,
  blobRadius,
  burstFragments,
  burstScale,
  closedPath,
  type Point,
} from "@/domain/aero-shape";
import type { AeroParams } from "@/domain/aero-states";

/** Side of the transparent square the drop is drawn in: room for the stretch (design.md §9.4). */
const ZONE = 140;

/** Everything needed to draw one frame. */
export type AeroBlobFrame = {
  x: number; // centre of the drop on the screen, in px
  y: number;
  r0: number; // base radius, in px
  params: AeroParams; // current (interpolated) parameters
  time: number; // seconds since the start, for breathing and pulsation
  phase: number; // phase of the ripples
  velocity: Point; // smoothed speed of the drop, in px/s, for the stretch
  burst: number; // progress of the burst of an error, 0 to 1; 1: no burst
};

/**
 * Colour of the drop: the accent, mixed with the muted colour by --dull (0 to 1), a CSS
 * variable that draw() writes. Tokens only: it follows the dark theme by itself.
 */
const FILL = "color-mix(in srgb, var(--text-muted) calc(var(--dull, 0) * 100%), var(--accent))";

/** id of the "goo" filter, which melts the fragments of the burst into the drop. */
const GOO_ID = "aero-goo";

/** What the parent can ask of the drop, through its ref: `blobRef.current.draw(frame)`. */
export type AeroBlobHandle = {
  draw: (frame: AeroBlobFrame) => void;
};

type AeroBlobProps = {
  ref: Ref<AeroBlobHandle>;
  /** Text of the button for screen readers (the drop itself has no text). */
  label: string;
  onClick: () => void;
  /** The mouse enters (true) or leaves (false) the button. Never called for a finger. */
  onHoverChange: (hovered: boolean) => void;
};

/**
 * Aero's drop (design.md §9.3 and §9.4): a transparent 140 px square, fixed to the screen,
 * which lets clicks through, with the drop drawn at its centre and a round 44 px button.
 * React renders it once; `draw` then updates the SVG directly, without any re-render.
 */
export function AeroBlob({ ref, label, onClick, onHoverChange }: AeroBlobProps) {
  const zoneRef = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const groupRef = useRef<SVGGElement>(null);
  const pathRef = useRef<SVGPathElement>(null);
  // Last values written: they change rarely, so they are written only on a change.
  const written = useRef({ opacity: -1, blur: -1, dull: -1, bursting: false });

  useImperativeHandle(ref, () => ({
    draw({ x, y, r0, params, time, phase, velocity, burst }) {
      const zone = zoneRef.current;
      const svg = svgRef.current;
      const group = groupRef.current;
      const path = pathRef.current;
      if (zone === null || svg === null || group === null || path === null) {
        return;
      }
      // Place: move the whole square. A transform does not trigger a new layout of the page.
      zone.style.transform = `translate3d(${(x - ZONE / 2).toFixed(2)}px,${(y - ZONE / 2).toFixed(2)}px,0)`;

      // Shape: the outline is computed again at each frame (domain/aero-shape.ts).
      const radius = blobRadius(r0, params, time) * burstScale(burst);
      path.setAttribute("d", closedPath(blobPoints(radius, params, phase, velocity)));

      // Burst (error): the fragments go out and come back; the goo filter, costly, is only
      // on meanwhile. One last pass after the end puts the fragments back to radius 0.
      const bursting = burst < 1;
      if (bursting || written.current.bursting) {
        if (bursting !== written.current.bursting) {
          written.current.bursting = bursting;
          if (bursting) {
            group.setAttribute("filter", `url(#${GOO_ID})`);
          } else {
            group.removeAttribute("filter");
          }
        }
        const circles = group.querySelectorAll("circle");
        burstFragments(r0, burst, params.vis).forEach((fragment, index) => {
          circles[index].setAttribute("cx", fragment.x.toFixed(2));
          circles[index].setAttribute("cy", fragment.y.toFixed(2));
          circles[index].setAttribute("r", fragment.radius.toFixed(2));
        });
      }

      if (Math.abs(params.op - written.current.opacity) > 0.004) {
        written.current.opacity = params.op;
        svg.style.opacity = params.op.toFixed(3);
      }
      if (Math.abs(params.blur - written.current.blur) > 0.03) {
        written.current.blur = params.blur;
        svg.style.filter = params.blur > 0.04 ? `blur(${params.blur.toFixed(2)}px)` : "";
      }
      if (Math.abs(params.dull - written.current.dull) > 0.01) {
        written.current.dull = params.dull;
        group.style.setProperty("--dull", params.dull.toFixed(2));
      }
    },
  }));

  return (
    <div
      ref={zoneRef}
      data-aero // a press on the drop is not "elsewhere" (AeroLayer)
      // pointer-events-none: the square never takes a click meant for the page under it.
      // will-change-transform: the browser keeps the square on its own layer, cheap to move.
      className="pointer-events-none fixed top-0 left-0 z-50 size-[140px] will-change-transform"
    >
      {/* viewBox centred on (0, 0): the outline is computed around the centre of the drop.
          Opacity 0 until the first frame: nothing is drawn on the server. */}
      <svg
        ref={svgRef}
        viewBox="-70 -70 140 140"
        aria-hidden="true"
        className="block size-[140px] overflow-visible"
        style={{ opacity: 0 }}
      >
        <defs>
          {/* Blur, then keep only what is opaque enough: close shapes merge like drops. */}
          <filter id={GOO_ID} x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur in="SourceGraphic" stdDeviation="2.4" />
            <feColorMatrix values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 20 -8" />
          </filter>
        </defs>
        <g ref={groupRef} style={{ fill: FILL }}>
          <path ref={pathRef} />
          {/* The 4 fragments of the burst, of radius 0 the rest of the time. */}
          <circle r="0" />
          <circle r="0" />
          <circle r="0" />
          <circle r="0" />
        </g>
      </svg>
      {/* The clickable part: a 44 px circle at the centre (48 = (140 − 44) / 2). */}
      <button
        type="button"
        aria-label={label}
        onClick={onClick}
        // A tap also fires "enter" (a finger enters on contact): mouse only.
        onPointerEnter={(event) => {
          if (event.pointerType === "mouse") onHoverChange(true);
        }}
        onPointerLeave={() => onHoverChange(false)}
        className="pointer-events-auto absolute top-12 left-12 size-11 cursor-pointer rounded-full [-webkit-tap-highlight-color:transparent] focus-visible:outline-[1.5px] focus-visible:-outline-offset-4 focus-visible:outline-accent"
      />
    </div>
  );
}
