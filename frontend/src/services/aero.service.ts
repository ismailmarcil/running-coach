// Aero, the coach: its text for each place (the EF card of Progress, the Activity page).
// Server only: called by the Server Actions (actions/aero.ts), never by a client component.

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

/**
 * Aero's text for one run, read against the 8 weeks before it (GET /api/aero/activity/{id}).
 * `id` is the URL segment, as text: the API checks it. An unknown run (404) or an id that is
 * not a number (422) is thrown as an ApiError, like any other failure. The API may call the
 * language model: a few seconds when the text is not in its cache.
 */
export function getAeroActivity(id: string): Promise<AeroAnswer> {
  return apiGet<AeroAnswer>(`/api/aero/activity/${encodeURIComponent(id)}`);
}
