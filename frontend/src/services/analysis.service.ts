// Analyses of a run (backend F9). Server only: called by pages, never by client components.

import "server-only";

import { ApiError, apiGet } from "@/lib/api/client";
import type { ActivityAnalysis } from "@/lib/api/types";

/**
 * EF and decoupling of one run (GET /api/activities/{id}/analysis), or null when there is
 * no such run. A run that cannot be analysed is not null: it comes back with
 * analysable = false and its reasons. Same id handling as getActivity: 404 and 422 mean
 * "no such run", any other error is thrown.
 */
export async function getActivityAnalysis(id: string): Promise<ActivityAnalysis | null> {
  try {
    return await apiGet<ActivityAnalysis>(
      `/api/activities/${encodeURIComponent(id)}/analysis`,
    );
  } catch (error) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 422)) {
      return null;
    }
    throw error;
  }
}
