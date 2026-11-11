import { describe, expect, it } from "vitest";

import { type LapSpanLike, portionGeometry } from "@/domain/portion-geometry";

/** Laps 1..n, back to back, with the given durations in seconds. */
function lapsOf(durations: number[]): LapSpanLike[] {
  let start = 0;
  return durations.map((duration, k) => {
    const lap = { index: k + 1, start_duration_s: start, end_duration_s: start + duration };
    start += duration;
    return lap;
  });
}

describe("portionGeometry", () => {
  it("puts the middle halfway through the middle lap when laps are equal", () => {
    // 5 laps of 300 s, portion = all: middle at 750 s, in lap 3 (slot 2), at half of it.
    const geometry = portionGeometry({ first_lap: 1, last_lap: 5 }, lapsOf([300, 300, 300, 300, 300]));
    expect(geometry).toEqual({ firstSlot: 0, lastSlot: 4, middle: 2.5 });
  });

  it("places the middle in time, not in number of laps", () => {
    // Laps of 600, 100, 100 s: from 0 to 800 s, middle at 400 s, inside lap 1 (slot 0),
    // at 400 / 600 of it. Counting laps would put it in lap 2, the middle one of three.
    const geometry = portionGeometry({ first_lap: 1, last_lap: 3 }, lapsOf([600, 100, 100]));
    expect(geometry).toEqual({ firstSlot: 0, lastSlot: 2, middle: 400 / 600 });
  });

  it("is right on the 17-lap fixture, whose laps last different times", () => {
    // 24725700236: portion = laps 1 to 3 (API), lap cumuls in s as the API returns them.
    const laps = [
      { index: 1, start_duration_s: 0, end_duration_s: 407.296 },
      { index: 2, start_duration_s: 407.296, end_duration_s: 827.218 },
      { index: 3, start_duration_s: 827.218, end_duration_s: 1248.884 },
      { index: 4, start_duration_s: 1248.884, end_duration_s: 1656.059 },
    ];
    const geometry = portionGeometry({ first_lap: 1, last_lap: 3 }, laps);
    // Middle at 1248.884 / 2 = 624.442 s, in lap 2: (624.442 - 407.296) / 419.922 ≈ 0.517.
    expect(geometry?.firstSlot).toBe(0);
    expect(geometry?.lastSlot).toBe(2);
    expect(geometry?.middle).toBeCloseTo(1.5171, 4);
  });

  it("finds laps by number, not by position", () => {
    // Numbers 10, 11, 12 drawn in slots 0, 1, 2. Portion 11..12: from 300 to 900 s, middle
    // at 600 s, exactly where lap 11 ends: start of lap 12, slot 2.
    const laps = lapsOf([300, 300, 300]).map((lap) => ({ ...lap, index: lap.index + 9 }));
    const geometry = portionGeometry({ first_lap: 11, last_lap: 12 }, laps);
    expect(geometry).toEqual({ firstSlot: 1, lastSlot: 2, middle: 2 });
  });

  it("puts the middle of a one-lap portion halfway through that lap", () => {
    const geometry = portionGeometry({ first_lap: 2, last_lap: 2 }, lapsOf([300, 400, 300]));
    expect(geometry).toEqual({ firstSlot: 1, lastSlot: 1, middle: 1.5 });
  });

  it("returns null when a lap of the portion is not drawn", () => {
    expect(portionGeometry({ first_lap: 2, last_lap: 7 }, lapsOf([300, 300, 300]))).toBeNull();
  });
});
