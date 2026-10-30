// Activity cards (backend F4). Server only: called by pages, never by client components.

import "server-only";

import type { Period } from "@/domain/period";
import { apiGet } from "@/lib/api/client";
import type { Activity } from "@/lib/api/types";

import { toPeriodQuery } from "./period-query";

/** Runs of the period (exact dates, both included), newest first (GET /api/activities). */
export function listActivities(period: Period): Promise<Activity[]> {
  return apiGet<Activity[]>("/api/activities", toPeriodQuery(period));
}
