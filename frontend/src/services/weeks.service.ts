// Weekly summary (backend F5). Server only: called by pages, never by client components.

import "server-only";

import type { Period } from "@/domain/period";
import type { TypeFilter } from "@/domain/type-filter";
import { apiGet } from "@/lib/api/client";
import type { WeekList } from "@/lib/api/types";

import { toPeriodFilterQuery } from "./period-filter-query";

/**
 * Whole ISO weeks of the period, newest first, empty weeks included (GET /api/weeks).
 * The totals only count the runs that pass the type filter (done by the API).
 */
export function getWeeks(period: Period, filter: TypeFilter): Promise<WeekList> {
  return apiGet<WeekList>("/api/weeks", toPeriodFilterQuery(period, filter));
}
