// Weekly summary (backend F5). Server only: called by pages, never by client components.

import "server-only";

import type { Period } from "@/domain/period";
import { apiGet } from "@/lib/api/client";
import type { WeekList } from "@/lib/api/types";

import { toPeriodQuery } from "./period-query";

/** Whole ISO weeks of the period, newest first, empty weeks included (GET /api/weeks). */
export function getWeeks(period: Period): Promise<WeekList> {
  return apiGet<WeekList>("/api/weeks", toPeriodQuery(period));
}
