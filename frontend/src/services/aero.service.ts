// Aero, the coach: its text for the EF card of the Progress page. Server only: called by
// the Server Action (actions/aero.ts), never by a client component.

import "server-only";

import type { Period } from "@/domain/period";
import type { TypeFilter } from "@/domain/type-filter";
import { apiGet } from "@/lib/api/client";
import type { AeroAnswer } from "@/lib/api/types";

import { toPeriodFilterQuery } from "./period-filter-query";

/**
 * Aero's text for the period and the filter of the EF card (GET /api/aero/progress-ef).
 * The API may call the language model: a few seconds when the text is not in its cache.
 */
export function getAeroProgressEf(period: Period, filter: TypeFilter): Promise<AeroAnswer> {
  return apiGet<AeroAnswer>("/api/aero/progress-ef", toPeriodFilterQuery(period, filter));
}
