import { describe, expect, it } from "vitest";

import { niceScale, scaleX, scaleY } from "@/domain/chart-scale";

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

describe("scaleY", () => {
  it("puts 0 at the bottom and max at the top", () => {
    expect(scaleY(0, 50, 10, 190)).toBe(190);
    expect(scaleY(50, 50, 10, 190)).toBe(10);
    expect(scaleY(25, 50, 10, 190)).toBe(100);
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
