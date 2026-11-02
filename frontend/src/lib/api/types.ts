// Readable names for the API types generated in schema.ts, so that no other file writes
// components["schemas"][...]. Aliases only: the shapes always come from the backend.

import type { components } from "./schema";

type Schemas = components["schemas"];

/** One run as listed (backend: ActivityCard). Named Activity to leave ActivityCard to the component. */
export type Activity = Schemas["ActivityCard"];

/** One run with all its laps: { card: Activity, laps: [...] } (GET /api/activities/{id}). */
export type ActivityDetail = Schemas["ActivityDetail"];

/** One ISO week: totals and its runs (backend: WeekSummary). */
export type Week = Schemas["WeekSummary"];

/** Response of /api/weeks: { weeks: Week[] }, the envelope where period totals will be added. */
export type WeekList = Schemas["WeekList"];
