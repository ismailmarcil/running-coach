// Progress page: EF over time (backend "évolution de l'EF") and pace by heart-rate band
// (science.md §14). Server only: called by pages, never by client components.

import "server-only";

import type { Period } from "@/domain/period";
import type { TypeFilter } from "@/domain/type-filter";
import { apiGet } from "@/lib/api/client";
import type { EfSeries, SpeedByHrBandResult } from "@/lib/api/types";

import { toPeriodFilterQuery } from "./period-filter-query";

/**
 * EF of the eligible runs of the period, oldest first, with the 4-week average, the overall
 * trend and its change (GET /api/analysis/ef). Only the runs that pass the type filter count,
 * including the runs before the period that feed the 4-week average (done by the API).
 */
export function getEfSeries(period: Period, filter: TypeFilter): Promise<EfSeries> {
  return apiGet<EfSeries>("/api/analysis/ef", toPeriodFilterQuery(period, filter));
}

/**
 * Pace per heart-rate band of the runs of the period that pass the type filter (GET
 * /api/analysis/speed-by-hr-band): the bands, their paces and counts, and the HR max used.
 */
export function getSpeedByHrBand(period: Period, filter: TypeFilter): Promise<SpeedByHrBandResult> {
  return apiGet<SpeedByHrBandResult>(
    "/api/analysis/speed-by-hr-band",
    toPeriodFilterQuery(period, filter),
  );
}
