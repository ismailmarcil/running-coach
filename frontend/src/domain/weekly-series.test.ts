import { describe, expect, it } from "vitest";

import { toWeeklySeries, type WeekLike } from "@/domain/weekly-series";

// As the API sends them: newest first. Weeks of 19/10, 12/10, 05/10 and 28/09/2026.
const WEEKS: WeekLike[] = [
  { week_start: "2026-10-19", distance_m: 29600, duration_s: 10140, run_count: 4 },
  { week_start: "2026-10-12", distance_m: 0, duration_s: 0, run_count: 0 },
  { week_start: "2026-10-05", distance_m: 16004.48, duration_s: 6536.12, run_count: 1 },
  { week_start: "2026-09-28", distance_m: 8000, duration_s: 2700, run_count: 2 },
];

describe("toWeeklySeries", () => {
  it("puts the weeks oldest first", () => {
    const series = toWeeklySeries(WEEKS, "distance");

    expect(series.weeks.map((week) => week.week_start)).toEqual([
      "2026-09-28",
      "2026-10-05",
      "2026-10-12",
      "2026-10-19",
    ]);
  });

  it("gives the metric in kilometers, hours or runs", () => {
    expect(toWeeklySeries(WEEKS, "distance").values).toEqual([8, 16.00448, 0, 29.6]);
    expect(toWeeklySeries(WEEKS, "time").values).toEqual([0.75, 6536.12 / 3600, 0, 10140 / 3600]);
    expect(toWeeklySeries(WEEKS, "runs").values).toEqual([2, 1, 0, 4]);
  });

  it("marks the first week of each month (Monday on day 1 to 7)", () => {
    // 28/09 belongs to September but is not its first week; 05/10 is October's.
    expect(toWeeklySeries(WEEKS, "runs").monthStarts).toEqual([1]);
  });

  it("does not modify the API array", () => {
    const copy = [...WEEKS];

    toWeeklySeries(WEEKS, "runs");

    expect(WEEKS).toEqual(copy);
  });
});
