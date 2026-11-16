import { describe, expect, it } from "vitest";

import {
  advancePhase,
  baseRadius,
  blobPoints,
  blobRadius,
  burstFragments,
  burstScale,
  closedPath,
  jitterOffset,
  type Point,
} from "@/domain/aero-shape";

const STILL: Point = { x: 0, y: 0 };

/** Smallest and largest x and y of an outline. */
function bounds(points: Point[]) {
  const xs = points.map((point) => point.x);
  const ys = points.map((point) => point.y);
  return {
    left: Math.min(...xs),
    right: Math.max(...xs),
    top: Math.min(...ys), // y points down: the top is the smallest y
    bottom: Math.max(...ys),
  };
}

describe("baseRadius", () => {
  it("is 4.5 % of the smaller side of the screen", () => {
    expect(baseRadius(400, 900)).toBeCloseTo(18, 10);
    expect(baseRadius(900, 400)).toBeCloseTo(18, 10);
  });

  it("stays between 15 and 22 px", () => {
    expect(baseRadius(320, 568)).toBe(15); // 14.4 before the bound
    expect(baseRadius(1440, 900)).toBe(22); // 40.5 before the bound
  });
});

describe("blobRadius", () => {
  it("is R0 × size × vis at time 0", () => {
    expect(blobRadius(20, { size: 0.5, vis: 1, breath: 0.03, pulse: 0.04 }, 0)).toBeCloseTo(10, 10);
    expect(blobRadius(20, { size: 0.5, vis: 0, breath: 0.03, pulse: 0.04 }, 0)).toBe(0);
  });

  it("breathes: ± breath around the radius", () => {
    const params = { size: 1, vis: 1, breath: 0.1, pulse: 0 };
    const quarterCycle = Math.PI / 2 / 1.15; // sin(1.15 t) = 1
    expect(blobRadius(20, params, quarterCycle)).toBeCloseTo(22, 10);
    expect(blobRadius(20, params, 3 * quarterCycle)).toBeCloseTo(18, 10);
  });
});

describe("advancePhase", () => {
  it("advances by speed × π per second", () => {
    expect(advancePhase(1, 0.5, 2)).toBeCloseTo(1 + Math.PI, 10);
  });
});

describe("burst", () => {
  it("shrinks the drop to half its radius at mid-burst, and not at all at both ends", () => {
    expect(burstScale(0)).toBe(1);
    expect(burstScale(0.5)).toBeCloseTo(0.5, 10);
    expect(burstScale(1)).toBe(1);
  });

  it("has 4 fragments, of radius 0 when there is no burst", () => {
    const fragments = burstFragments(20, 1, 1);
    expect(fragments).toHaveLength(4);
    for (const fragment of fragments) {
      expect(fragment.radius).toBe(0);
    }
  });

  it("sends them out to R0 × 1.25 and R0 × 1.55 at mid-burst", () => {
    const distances = burstFragments(20, 0.5, 1).map((fragment) => Math.hypot(fragment.x, fragment.y));
    expect(distances[0]).toBeCloseTo(25, 10);
    expect(distances[1]).toBeCloseTo(31, 10);
    expect(distances[2]).toBeCloseTo(25, 10);
    expect(distances[3]).toBeCloseTo(31, 10);
    expect(burstFragments(20, 0.5, 1)[0].radius).toBeCloseTo(5.4, 10); // R0 × 0.27
  });

  it("sends them in four different directions", () => {
    const [a, b, c, d] = burstFragments(20, 0.5, 1);
    expect(a.x > 0 && a.y > 0).toBe(true); // angle 0.5 rad: right and down
    expect(b.x < 0 && b.y > 0).toBe(true);
    expect(c.x < 0 && c.y < 0).toBe(true);
    expect(d.x > 0 && d.y < 0).toBe(true);
  });

  it("hides the fragments with the drop (vis 0)", () => {
    expect(burstFragments(20, 0.5, 0)[0].radius).toBe(0);
  });
});

describe("jitterOffset", () => {
  it("is zero without jit, and within ±1.2 px and ±1.0 px with it", () => {
    expect(jitterOffset(3, 0)).toEqual({ x: 0, y: 0 });
    expect(jitterOffset(0, 1)).toEqual({ x: 0, y: 1 });
    expect(jitterOffset(Math.PI / 2 / 2.1, 1).x).toBeCloseTo(1.2, 10);
  });
});

describe("blobPoints", () => {
  it("is a perfect circle of 40 points without ripple, slump or movement", () => {
    const points = blobPoints(10, { amp: 0, sag: 0 }, 0.7, STILL);
    expect(points).toHaveLength(40);
    for (const point of points) {
      expect(Math.hypot(point.x, point.y)).toBeCloseTo(10, 10);
    }
  });

  it("ripples the edge by at most ± amp", () => {
    const points = blobPoints(10, { amp: 0.1, sag: 0 }, 0.7, STILL);
    const radii = points.map((point) => Math.hypot(point.x, point.y));
    expect(Math.max(...radii)).toBeLessThanOrEqual(11);
    expect(Math.min(...radii)).toBeGreaterThanOrEqual(9);
    expect(Math.max(...radii) - Math.min(...radii)).toBeGreaterThan(0.5);
  });

  it("slumps: wider, flatter, sitting lower, flattened from below", () => {
    const round = bounds(blobPoints(10, { amp: 0, sag: 0 }, 0, STILL));
    const slumped = bounds(blobPoints(10, { amp: 0, sag: 1 }, 0, STILL));
    // sag 1, radius 10: x × 1.16; top at −10 × 0.72 + 2.2; bottom at 10 × 0.72 × 0.65 + 2.2.
    expect(slumped.right).toBeCloseTo(11.6, 10);
    expect(slumped.top).toBeCloseTo(-5, 10);
    expect(slumped.bottom).toBeCloseTo(6.88, 10);
    expect(slumped.right - slumped.left).toBeGreaterThan(round.right - round.left);
    expect(slumped.bottom - slumped.top).toBeLessThan(round.bottom - round.top);
    // The middle of the drop goes down (y grows downwards)...
    expect((slumped.top + slumped.bottom) / 2).toBeGreaterThan((round.top + round.bottom) / 2);
    // ...and the part under the widest line is thinner than the part above it.
    expect(slumped.bottom - 2.2).toBeLessThan(2.2 - slumped.top);
  });

  it("stretches along the movement and thins across it, up to 32 %", () => {
    const points = bounds(blobPoints(10, { amp: 0, sag: 0 }, 0, { x: 2600, y: 0 }));
    expect(points.right).toBeCloseTo(13.2, 10); // × (1 + 0.32)
    expect(points.bottom).toBeCloseTo(10 * (1 - 0.32 * 0.45), 10);
  });

  it("stretches half as much at half the limit speed", () => {
    const points = bounds(blobPoints(10, { amp: 0, sag: 0 }, 0, { x: 0, y: 208 }));
    expect(points.bottom).toBeCloseTo(11.6, 10); // 208 / 1300 = 0.16
  });
});

describe("closedPath", () => {
  it("is closed: one move, one curve per point, then Z", () => {
    const d = closedPath(blobPoints(10, { amp: 0.1, sag: 0.8 }, 2, STILL));
    expect(d.startsWith("M")).toBe(true);
    expect(d.endsWith("Z")).toBe(true);
    expect(d.match(/M/g)).toHaveLength(1);
    expect(d.match(/Q/g)).toHaveLength(40);
  });

  it("ends where it starts", () => {
    const d = closedPath(blobPoints(10, { amp: 0.1, sag: 0.8 }, 2, STILL));
    const start = d.slice(1, d.indexOf("Q"));
    expect(d.endsWith(` ${start}Z`)).toBe(true);
  });

  it("goes through the middles of the points, with the points as control points", () => {
    const square: Point[] = [
      { x: 0, y: 0 },
      { x: 10, y: 0 },
      { x: 10, y: 10 },
      { x: 0, y: 10 },
    ];
    expect(closedPath(square)).toBe(
      "M5.00 0.00Q10.00 0.00 10.00 5.00Q10.00 10.00 5.00 10.00Q0.00 10.00 0.00 5.00Q0.00 0.00 5.00 0.00Z",
    );
  });
});
