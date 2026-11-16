// Outline of Aero's drop (design.md §9.3): from the current parameters, the time, the phase
// of the ripples and the speed of the drop, to the `d` attribute of an SVG path.
// Coordinates are in px, relative to the centre of the drop, y pointing down (as in SVG).
// Pure: no React, no DOM. The input types are described here (domain/ imports nothing).

export type Point = { x: number; y: number };

/** Number of points on the outline. */
const POINT_COUNT = 40;

/** Base radius R0: 4.5 % of the smaller side of the screen, kept between 15 and 22 px. */
export function baseRadius(viewportWidth: number, viewportHeight: number): number {
  return Math.max(15, Math.min(22, Math.min(viewportWidth, viewportHeight) * 0.045));
}

/** The parameters the radius depends on (a subset of AeroParams, which fits). */
export type RadiusParams = { size: number; vis: number; breath: number; pulse: number };

/**
 * Current radius: R = R0 × size × vis × (1 + breath × sin(1.15 t) + pulse × sin(4.4 t)),
 * t in seconds. Breathing is slow (a cycle in about 5.5 s), the pulsation fast (1.4 s).
 */
export function blobRadius(r0: number, params: RadiusParams, time: number): number {
  const beat = params.breath * Math.sin(1.15 * time) + params.pulse * Math.sin(4.4 * time);
  return r0 * params.size * params.vis * (1 + beat);
}

/** The ripples move on: their phase advances by speed × π per second. */
export function advancePhase(phase: number, speed: number, dt: number): number {
  return phase + dt * speed * Math.PI;
}

/** The burst of an error lasts this long, in seconds. */
export const BURST_SECONDS = 1.2;

/**
 * How far the burst is out, 0 to 1, from its progress (0 at the start, 1 at the end and
 * when there is no burst): out and back, sin(π × progress).
 */
function burstSwell(progress: number): number {
  return progress < 1 ? Math.sin(Math.PI * progress) : 0;
}

/** The drop shrinks while its fragments are out: down to half its radius at mid-burst. */
export function burstScale(progress: number): number {
  return 1 - 0.5 * burstSwell(progress);
}

/** A fragment of the burst: a small circle, relative to the centre of the drop. */
export type Fragment = { x: number; y: number; radius: number };

/**
 * The 4 fragments of the burst: they leave in four directions (a quarter turn apart,
 * slightly uneven), two of them a little further, up to R0 × 1.25 or 1.55, then come back
 * and melt into the drop. Radius 0 when there is no burst.
 */
export function burstFragments(r0: number, progress: number, vis: number): Fragment[] {
  const swell = burstSwell(progress);
  return [0, 1, 2, 3].map((i) => {
    const odd = i % 2;
    const angle = 0.5 + (i * Math.PI) / 2 + odd * 0.35;
    const distance = r0 * (1.25 + 0.3 * odd) * swell;
    return {
      x: Math.cos(angle) * distance,
      y: Math.sin(angle) * distance,
      radius: r0 * 0.27 * Math.sqrt(swell) * vis,
    };
  });
}

/**
 * Small movement in place (`jit`, 0 to 1): the offset of the anchor at time t, at most
 * ±1.2 px in x and ±1.0 px in y, on two different rhythms so that it never loops visibly.
 */
export function jitterOffset(time: number, jit: number): Point {
  return { x: Math.sin(2.1 * time) * 1.2 * jit, y: Math.cos(1.7 * time) * 1.0 * jit };
}

/**
 * The 40 points of the outline, in four steps:
 * 1. a circle of the given radius, whose edge ripples: three sine waves of 2, 3 and 5 lobes,
 *    which turn at different speeds with the phase, scaled by `amp`;
 * 2. the slump (`sag`): wider, flatter, the lower half flatter still, then all of it lower;
 * 3. the stretch along the movement: `velocity` is the smoothed speed of the drop, in px/s;
 * 4. nothing else: the caller places the drop on the page.
 */
export function blobPoints(
  radius: number,
  shape: { amp: number; sag: number },
  phase: number,
  velocity: Point,
): Point[] {
  const { amp, sag } = shape;
  const speed = Math.hypot(velocity.x, velocity.y);
  // Stretch: up to 32 % at 416 px/s and more. Below 1 px/s the direction means nothing:
  // take "down", the stretch is then close to zero anyway.
  const stretch = Math.min(speed / 1300, 0.32);
  const ux = speed > 1 ? velocity.x / speed : 0;
  const uy = speed > 1 ? velocity.y / speed : 1;

  const points: Point[] = [];
  for (let i = 0; i < POINT_COUNT; i++) {
    const theta = (i / POINT_COUNT) * Math.PI * 2;
    const wave =
      0.5 * Math.sin(2 * theta + phase) +
      0.3 * Math.sin(3 * theta - 1.3 * phase + 1.7) +
      0.2 * Math.sin(5 * theta + 0.7 * phase + 4.1);
    const r = radius * (1 + amp * wave);

    let x = r * Math.cos(theta) * (1 + 0.16 * sag);
    let y = r * Math.sin(theta) * (1 - 0.28 * sag);
    if (y > 0) {
      y *= 1 - 0.35 * sag; // lower half (y points down): flattened once more
    }
    y += radius * 0.22 * sag;

    // `along` is the part of the point that lies in the direction of the movement: it is
    // lengthened by `stretch`; the rest (across) is thinned by 0.45 × stretch.
    const along = x * ux + y * uy;
    x += ux * along * stretch - (x - ux * along) * stretch * 0.45;
    y += uy * along * stretch - (y - uy * along) * stretch * 0.45;

    points.push({ x, y });
  }
  return points;
}

/**
 * A closed, smooth SVG path through the points: it starts at the middle of the first two
 * points, then each point is the control point of a quadratic Bézier curve that ends at the
 * middle of the next two. The curve touches the middles, never the points: no corner.
 */
export function closedPath(points: Point[]): string {
  const count = points.length;
  const middle = (a: Point, b: Point) =>
    `${((a.x + b.x) / 2).toFixed(2)} ${((a.y + b.y) / 2).toFixed(2)}`;

  let d = `M${middle(points[0], points[1 % count])}`;
  for (let i = 1; i <= count; i++) {
    const control = points[i % count];
    const next = points[(i + 1) % count];
    d += `Q${control.x.toFixed(2)} ${control.y.toFixed(2)} ${middle(control, next)}`;
  }
  return `${d}Z`;
}
