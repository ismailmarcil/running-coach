import { describe, expect, it } from "vitest";

import {
  alignedRange,
  CLOCK_STEPS,
  dateTicks,
  FINE_STEPS,
  niceRange,
  paddedRange,
  niceRangeAbove,
  niceScale,
  scaleX,
  scaleXByDate,
  scaleY,
  scaleYBetween,
  splitAtNulls,
} from "@/domain/chart-scale";

describe("niceScale", () => {
  it("picks a round step giving about 5 graduations", () => {
    expect(niceScale(42)).toEqual({ max: 50, ticks: [0, 10, 20, 30, 40, 50] });
    expect(niceScale(7.3)).toEqual({ max: 8, ticks: [0, 2, 4, 6, 8] });
  });

  it("keeps the max when it already falls on a graduation", () => {
    expect(niceScale(20).max).toBe(20);
  });

  it("uses half steps for small values", () => {
    expect(niceScale(2.2).ticks).toEqual([0, 0.5, 1, 1.5, 2, 2.5]);
  });

  it("never goes below minStep (counts of runs)", () => {
    expect(niceScale(2, 1).ticks).toEqual([0, 1, 2]);
  });

  it("gives one step when every value is 0", () => {
    expect(niceScale(0)).toEqual({ max: 0.5, ticks: [0, 0.5] });
    expect(niceScale(0, 1)).toEqual({ max: 1, ticks: [0, 1] });
  });
});

describe("niceRange", () => {
  it("rounds both ends to a step, without starting at 0 (heart rate)", () => {
    expect(niceRange(141, 169)).toEqual({ min: 140, max: 170, ticks: [140, 150, 160, 170] });
  });

  it("uses clock steps for paces in seconds", () => {
    // 5:00 to 5:45 /km
    expect(niceRange(300, 345, CLOCK_STEPS).ticks).toEqual([300, 310, 320, 330, 340, 350]);
    // Intervals, 4:00 to 7:00 /km: one-minute steps, not 50 s
    expect(niceRange(240, 420, CLOCK_STEPS).ticks).toEqual([240, 300, 360, 420]);
  });

  it("gives one step when every value is the same (a single lap)", () => {
    expect(niceRange(330.4, 330.4, CLOCK_STEPS)).toEqual({ min: 330, max: 335, ticks: [330, 335] });
  });
});

describe("niceRangeAbove", () => {
  it("adds one step when the max falls on a graduation", () => {
    // Slowest lap at exactly 6:00 /km: the axis goes down to 6:15, so its bar is visible.
    expect(niceRangeAbove(300, 360, CLOCK_STEPS)).toEqual({
      min: 300,
      max: 375,
      ticks: [300, 315, 330, 345, 360, 375],
    });
  });

  it("is niceRange otherwise", () => {
    expect(niceRangeAbove(300, 345, CLOCK_STEPS)).toEqual(niceRange(300, 345, CLOCK_STEPS));
  });
});

describe("alignedRange", () => {
  it("gives exactly tickCount graduations, with the smallest round step that fits", () => {
    // 6 pace graduations; HR from 141 to 183: a step of 5 stops at 165, 10 reaches 190.
    expect(alignedRange(141, 183, 6, 1)).toEqual({
      min: 140,
      max: 190,
      ticks: [140, 150, 160, 170, 180, 190],
    });
  });

  it("starts strictly below the lowest value, so it is never on the bottom line", () => {
    expect(alignedRange(140, 170, 4, 1).ticks).toEqual([120, 140, 160, 180]);
  });

  it("works with the 2 graduations of a single lap", () => {
    expect(alignedRange(150, 150, 2, 1).ticks).toEqual([149, 150]);
  });
});

describe("scaleY", () => {
  it("puts 0 at the bottom and max at the top", () => {
    expect(scaleY(0, 50, 10, 190)).toBe(190);
    expect(scaleY(50, 50, 10, 190)).toBe(10);
    expect(scaleY(25, 50, 10, 190)).toBe(100);
  });
});

describe("scaleYBetween", () => {
  it("draws atBottom at the bottom and atTop at the top", () => {
    expect(scaleYBetween(140, 140, 170, 10, 190)).toBe(190);
    expect(scaleYBetween(170, 140, 170, 10, 190)).toBe(10);
  });

  it("inverts the axis when the bounds are swapped (fastest pace on top)", () => {
    expect(scaleYBetween(360, 360, 300, 10, 190)).toBe(190);
    expect(scaleYBetween(300, 360, 300, 10, 190)).toBe(10);
    expect(scaleYBetween(330, 360, 300, 10, 190)).toBe(100);
  });
});

describe("scaleX", () => {
  it("spreads items evenly from left to right", () => {
    expect([0, 1, 2].map((i) => scaleX(i, 3, 40, 640))).toEqual([40, 340, 640]);
  });

  it("centers a single item", () => {
    expect(scaleX(0, 1, 40, 640)).toBe(340);
  });
});

describe("niceRange with FINE_STEPS (EF axis)", () => {
  it("frames values around 1 with a fine round step, not from 0", () => {
    const { min, max, ticks } = niceRange(0.96, 1.07, FINE_STEPS);
    // Step 0.05: decimals are not exact in binary, hence toBeCloseTo.
    expect(min).toBeCloseTo(0.95);
    expect(max).toBeCloseTo(1.1);
    expect(ticks).toHaveLength(4);
    [0.95, 1.0, 1.05, 1.1].forEach((value, k) => expect(ticks[k]).toBeCloseTo(value));
  });
});

describe("scaleXByDate", () => {
  it("places a date by its real distance from the start", () => {
    expect(scaleXByDate("2026-08-24", "2026-08-24", "2026-09-07", 0, 140)).toBe(0);
    expect(scaleXByDate("2026-08-31", "2026-08-24", "2026-09-07", 0, 140)).toBe(70);
    expect(scaleXByDate("2026-09-07", "2026-08-24", "2026-09-07", 0, 140)).toBe(140);
  });

  it("is not shifted by a daylight saving change (Oct 25, 2026 in Europe)", () => {
    expect(scaleXByDate("2026-10-27", "2026-10-20", "2026-11-03", 0, 100)).toBe(50);
  });

  it("centers everything when the axis is a single day", () => {
    expect(scaleXByDate("2026-08-24", "2026-08-24", "2026-08-24", 40, 640)).toBe(340);
  });
});

describe("dateTicks", () => {
  it("labels every 2 weeks from the start when weekly labels would be too many (12W)", () => {
    expect(dateTicks("2026-08-24", "2026-11-15", 7)).toEqual([
      "2026-08-24",
      "2026-09-07",
      "2026-09-21",
      "2026-10-05",
      "2026-10-19",
      "2026-11-02",
    ]);
  });

  it("takes a smaller gap when there is room for more labels", () => {
    const ticks = dateTicks("2026-08-24", "2026-11-15", 20);
    expect(ticks).toHaveLength(12); // every week
    expect(ticks[1]).toBe("2026-08-31");
    expect(ticks[11]).toBe("2026-11-09");
  });

  it("gives the start date alone for a single day or no room", () => {
    expect(dateTicks("2026-08-24", "2026-08-24", 5)).toEqual(["2026-08-24"]);
    expect(dateTicks("2026-08-24", "2026-11-15", 1)).toEqual(["2026-08-24"]);
  });
});

describe("splitAtNulls", () => {
  it("cuts the values into runs at each null", () => {
    expect(splitAtNulls([1, 2, null, 3, null, null, 4, 5])).toEqual([[1, 2], [3], [4, 5]]);
  });

  it("ignores nulls at both ends", () => {
    expect(splitAtNulls([null, 1, 2, null])).toEqual([[1, 2]]);
  });

  it("gives no run without values", () => {
    expect(splitAtNulls([null, null])).toEqual([]);
    expect(splitAtNulls([])).toEqual([]);
  });
});

describe("paddedRange (pace axis: margin 10 s, step 30 s)", () => {
  it("from the step at or below (min - margin) to the one at or above (max + margin)", () => {
    // 327 - 10 = 317 -> 300; 450 + 10 = 460 -> 480.
    expect(paddedRange([422, 450, 327, 371], 10, 30)).toEqual({
      min: 300,
      max: 480,
      ticks: [300, 330, 360, 390, 420, 450, 480],
    });
  });

  it("a single value still gets an axis around it", () => {
    expect(paddedRange([434], 10, 30)).toEqual({ min: 420, max: 450, ticks: [420, 450] });
  });

  it("equal values: the same as one", () => {
    expect(paddedRange([434, 434], 10, 30)).toEqual(paddedRange([434], 10, 30));
  });

  it("values on a multiple of the step are kept off the axis ends by the margin", () => {
    expect(paddedRange([420, 450], 10, 30)).toEqual({
      min: 390,
      max: 480,
      ticks: [390, 420, 450, 480],
    });
  });
});
