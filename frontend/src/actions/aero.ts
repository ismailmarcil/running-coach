"use server"; // every export is a Server Action: called from the browser, run on the Next server

// Aero's text, asked on a click on the drop (design.md §9.6): a read, but one the browser
// triggers, so it goes through a Server Action like a write. A thin entry point to the
// service. Public (any client can call it with any arguments): nothing is checked here, the
// API validates the dates and the labels.

import type { Period } from "@/domain/period";
import type { TypeFilter } from "@/domain/type-filter";
import type { AeroAnswer } from "@/lib/api/types";
import { getAeroActivity, getAeroProgressEf } from "@/services/aero.service";

/** What every Server Action of Aero gives when anything goes wrong. */
const ERROR_ANSWER: AeroAnswer = { status: "error", headline: null, answer: null, cached: false };

/**
 * Aero's answer for the EF card. Never throws: whatever goes wrong (API unreachable, an
 * HTTP error, invalid arguments) comes back as the status "error", which the panel knows
 * how to show. An exception would only reach the browser as an opaque failure.
 */
export async function askAeroProgressEf(period: Period, filter: TypeFilter): Promise<AeroAnswer> {
  try {
    return await getAeroProgressEf(period, filter);
  } catch {
    return ERROR_ANSWER;
  }
}

/**
 * Aero's answer for one run (Activity page). Same rule: never throws; an unreachable API, an
 * HTTP error or an unknown run (404) come back as the status "error".
 */
export async function askAeroActivity(id: string): Promise<AeroAnswer> {
  try {
    return await getAeroActivity(id);
  } catch {
    return ERROR_ANSWER;
  }
}
