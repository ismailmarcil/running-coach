import { describe, expect, it } from "vitest";

import { type LapSpanLike, type PortionLike, portionGeometry } from "@/domain/portion-geometry";

/** Laps 1..n, back to back, with the given durations in seconds. */
function lapsOf(durations: number[]): LapSpanLike[] {
  let start = 0;
  return durations.map((duration, k) => {
    const lap = { index: k + 1, start_duration_s: start, end_duration_s: start + duration };
    start += duration;
    return lap;
  });
}

/** A portion of laps first..last whose first lap is kept whole (no warm-up cut in it). */
function whole(first: number, last: number): PortionLike {
  return { first_lap: first, last_lap: last, first_lap_fraction: 1 };
}

describe("portionGeometry", () => {
  it("puts the middle halfway through the middle lap when laps are equal", () => {
    // 5 laps of 300 s, portion = all: middle at 750 s, in lap 3 (slot 2), at half of it.
    const geometry = portionGeometry(whole(1, 5), lapsOf([300, 300, 300, 300, 300]));
    expect(geometry).toEqual({ firstSlot: 0, lastSlot: 4, start: 0, middle: 2.5 });
  });

  it("places the middle in time, not in number of laps", () => {
    // Laps of 600, 100, 100 s: from 0 to 800 s, middle at 400 s, inside lap 1 (slot 0),
    // at 400 / 600 of it. Counting laps would put it in lap 2, the middle one of three.
    const geometry = portionGeometry(whole(1, 3), lapsOf([600, 100, 100]));
    expect(geometry).toEqual({ firstSlot: 0, lastSlot: 2, start: 0, middle: 400 / 600 });
  });

  it("is right on the 17-lap fixture, whose laps last different times", () => {
    // 24725700236: portion = laps 1 to 3 (API), lap cumuls in s as the API returns them.
    const laps = [
      { index: 1, start_duration_s: 0, end_duration_s: 407.296 },
      { index: 2, start_duration_s: 407.296, end_duration_s: 827.218 },
      { index: 3, start_duration_s: 827.218, end_duration_s: 1248.884 },
      { index: 4, start_duration_s: 1248.884, end_duration_s: 1656.059 },
    ];
    const geometry = portionGeometry(whole(1, 3), laps);
    // Middle at 1248.884 / 2 = 624.442 s, in lap 2: (624.442 - 407.296) / 419.922 ≈ 0.517.
    expect(geometry?.firstSlot).toBe(0);
    expect(geometry?.lastSlot).toBe(2);
    expect(geometry?.middle).toBeCloseTo(1.5171, 4);
  });

  it("finds laps by number, not by position", () => {
    // Numbers 10, 11, 12 drawn in slots 0, 1, 2. Portion 11..12: from 300 to 900 s, middle
    // at 600 s, exactly where lap 11 ends: start of lap 12, slot 2.
    const laps = lapsOf([300, 300, 300]).map((lap) => ({ ...lap, index: lap.index + 9 }));
    const geometry = portionGeometry(whole(11, 12), laps);
    expect(geometry).toEqual({ firstSlot: 1, lastSlot: 2, start: 1, middle: 2 });
  });

  it("puts the middle of a one-lap portion halfway through that lap", () => {
    const geometry = portionGeometry(whole(2, 2), lapsOf([300, 400, 300]));
    expect(geometry).toEqual({ firstSlot: 1, lastSlot: 1, start: 1, middle: 1.5 });
  });

  it("starts inside the first lap when the warm-up cut falls in it", () => {
    // 5 laps of 400 s: the 10th minute (600 s) falls halfway through lap 2 (400 to 800 s).
    // Portion = laps 2 to 5, half of lap 2 kept: from 600 to 2000 s. The band starts at
    // slot 1 + 0.5; the middle is at 1300 s, in lap 4 (slot 3), at 100 / 400 of it.
    // Without the cut it would be at 1200 s, the start of lap 4 (slot 3 + 0).
    const portion = { first_lap: 2, last_lap: 5, first_lap_fraction: 0.5 };
    const geometry = portionGeometry(portion, lapsOf([400, 400, 400, 400, 400]));
    expect(geometry).toEqual({ firstSlot: 1, lastSlot: 4, start: 1.5, middle: 3.25 });
  });

  it("returns null when a lap of the portion is not drawn", () => {
    expect(portionGeometry(whole(2, 7), lapsOf([300, 300, 300]))).toBeNull();
  });
});
