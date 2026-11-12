// Activity cards (backend F4). Server only: called by pages, never by client components.

import "server-only";

import type { Period } from "@/domain/period";
import type { TypeFilter } from "@/domain/type-filter";
import { ApiError, apiGet } from "@/lib/api/client";
import type { Activity, ActivityDetail } from "@/lib/api/types";

import { toPeriodFilterQuery } from "./period-filter-query";

/**
 * Runs of the period (exact dates, both included) that pass the type filter, newest first
 * (GET /api/activities).
 */
export function listActivities(period: Period, filter: TypeFilter): Promise<Activity[]> {
  return apiGet<Activity[]>("/api/activities", toPeriodFilterQuery(period, filter));
}

/**
 * One run with its laps (GET /api/activities/{id}), or null when there is no such run.
 * `id` is the URL segment, as text: the API checks it (422 if not a number, 404 if unknown),
 * and both mean "no such run". Any other error is thrown.
 */
export async function getActivity(id: string): Promise<ActivityDetail | null> {
  try {
    return await apiGet<ActivityDetail>(`/api/activities/${encodeURIComponent(id)}`);
  } catch (error) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 422)) {
      return null;
    }
    throw error;
  }
}
