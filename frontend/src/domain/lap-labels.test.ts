import { describe, expect, it } from "vitest";

import { lapLabelStep, showsLapLabel } from "@/domain/lap-labels";

describe("lapLabelStep", () => {
  it("shows every number when they fit", () => {
    expect(lapLabelStep(10, 544)).toBe(1); // 54 px per lap
  });

  it("shows one in 2 when the laps are narrower than a number", () => {
    expect(lapLabelStep(17, 544)).toBe(2); // 32 px per lap
    expect(lapLabelStep(50, 1200)).toBe(2); // 24 px per lap, the scrolling minimum
  });

  it("goes up to one in 10, never more", () => {
    expect(lapLabelStep(100, 600)).toBe(10);
    expect(lapLabelStep(1000, 600)).toBe(10);
  });
});

describe("showsLapLabel", () => {
  const shown = (step: number, count: number) =>
    Array.from({ length: count }, (_, i) => i + 1).filter((lap) => showsLapLabel(lap, step));

  it("keeps the first lap, then the multiples of k", () => {
    expect(shown(1, 4)).toEqual([1, 2, 3, 4]);
    expect(shown(2, 7)).toEqual([1, 2, 4, 6]);
    expect(shown(5, 12)).toEqual([1, 5, 10]);
  });
});
