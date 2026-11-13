// Progress page: EF over time (backend "évolution de l'EF"). Server only: called by pages,
// never by client components.

import "server-only";

import type { Period } from "@/domain/period";
import type { TypeFilter } from "@/domain/type-filter";
import { apiGet } from "@/lib/api/client";
import type { EfSeries } from "@/lib/api/types";

import { toPeriodFilterQuery } from "./period-filter-query";

/**
 * EF of the eligible runs of the period, oldest first, with the 4-week average, the overall
 * trend and its change (GET /api/analysis/ef). Only the runs that pass the type filter count,
 * including the runs before the period that feed the 4-week average (done by the API).
 */
export function getEfSeries(period: Period, filter: TypeFilter): Promise<EfSeries> {
  return apiGet<EfSeries>("/api/analysis/ef", toPeriodFilterQuery(period, filter));
}
