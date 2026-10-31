// Weekly summaries of the API -> what the weekly chart draws. Display choices only:
// left-to-right time order, one metric in a readable unit, month labels. No value is
// added up or recomputed: every number comes from the API.
// Pure: the input type is described here, so domain/ imports nothing from the project.

/** The fields of an API week this module reads (the API type has more; it fits). */
export type WeekLike = {
  week_start: string; // Monday, "YYYY-MM-DD"
  distance_m: number;
  duration_s: number;
  run_count: number;
};

export type WeeklyMetric = "distance" | "time" | "runs";

export type WeeklySeries<W extends WeekLike> = {
  /** Oldest first (the API sends newest first): time flows from left to right. */
  weeks: W[];
  /** The metric of each week, in kilometers, hours or runs. */
  values: number[];
  /** Index of the first week of each month: where the month name goes under the axis. */
  monthStarts: number[];
};

export function toWeeklySeries<W extends WeekLike>(
  weeks: readonly W[],
  metric: WeeklyMetric,
): WeeklySeries<W> {
  const chronological = [...weeks].reverse();
  return {
    weeks: chronological,
    values: chronological.map((week) => metricValue(week, metric)),
    monthStarts: chronological.flatMap((week, index) => (isFirstWeekOfMonth(week) ? [index] : [])),
  };
}

function metricValue(week: WeekLike, metric: WeeklyMetric): number {
  switch (metric) {
    case "distance":
      return week.distance_m / 1000;
    case "time":
      return week.duration_s / 3600;
    case "runs":
      return week.run_count;
  }
}

/** The first week of a month is the one whose Monday falls on day 1 to 7. */
function isFirstWeekOfMonth(week: WeekLike): boolean {
  return Number(week.week_start.slice(8, 10)) <= 7;
}
