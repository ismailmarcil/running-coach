// Activity cards (backend F4). Server only: called by pages, never by client components.

import "server-only";

import type { Period } from "@/domain/period";
import type { TypeFilter } from "@/domain/type-filter";
import { ApiError, apiGet } from "@/lib/api/client";
import type {
  Activity,
  ActivityDetail,
  ActivityNeighbour,
  NeighbourDirection,
} from "@/lib/api/types";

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

/**
 * The run just before ("previous", older) or after ("next", newer) a run, by start time
 * (GET /api/activities/{id}/neighbour). Null at either end, and also when there is no such
 * run (404, 422): the page asks for the neighbours at the same time as the run itself, and
 * shows "not found" from getActivity's null. Any other error is thrown.
 */
export async function getActivityNeighbour(
  id: string,
  direction: NeighbourDirection,
): Promise<ActivityNeighbour | null> {
  try {
    return await apiGet<ActivityNeighbour | null>(
      `/api/activities/${encodeURIComponent(id)}/neighbour`,
      { direction },
    );
  } catch (error) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 422)) {
      return null;
    }
    throw error;
  }
}
