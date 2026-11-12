// Run labels (backend F10). Server only: called by pages and Server Actions, never by
// client components.

import "server-only";

import { ApiError, apiGet, apiPut } from "@/lib/api/client";
import type { ActivityLabels, Label } from "@/lib/api/types";

/** The label catalogue, in display order (GET /api/labels). */
export function getLabels(): Promise<Label[]> {
  return apiGet<Label[]>("/api/labels");
}

/**
 * Outcome of a label change, plain data so that it can cross the server / client border:
 * the labels now saved (display order), or the HTTP status of the failure (null: API
 * unreachable). Only the status is kept: the API's `detail` text is for developers.
 */
export type SaveLabelsResult =
  | { ok: true; labels: string[] }
  | { ok: false; status: number | null };

/**
 * Replace every label of a run (PUT /api/activities/{id}/labels). `id` is checked by the
 * API, as in getActivity (422 if not a number, 404 if unknown; 422 also for an unknown code).
 * An API failure is returned, not thrown: the caller is a click in the browser, not a page.
 */
export async function setActivityLabels(id: string, labels: string[]): Promise<SaveLabelsResult> {
  try {
    const saved = await apiPut<ActivityLabels>(
      `/api/activities/${encodeURIComponent(id)}/labels`,
      { labels } satisfies ActivityLabels,
    );
    return { ok: true, labels: saved.labels };
  } catch (error) {
    if (error instanceof ApiError) {
      return { ok: false, status: error.status };
    }
    throw error;
  }
}
