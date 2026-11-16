"use server"; // every export is a Server Action: called from the browser, run on the Next server

// Aero's text, asked on a click on the drop (design.md §9.6): a read, but one the browser
// triggers, so it goes through a Server Action like a write. A thin entry point to the
// service. Public (any client can call it with any arguments): nothing is checked here, the
// API validates the dates and the labels.

import type { Period } from "@/domain/period";
import type { TypeFilter } from "@/domain/type-filter";
import type { AeroAnswer } from "@/lib/api/types";
import { getAeroProgressEf } from "@/services/aero.service";

/**
 * Aero's answer for the EF card. Never throws: whatever goes wrong (API unreachable, an
 * HTTP error, invalid arguments) comes back as the status "error", which the panel knows
 * how to show. An exception would only reach the browser as an opaque failure.
 */
export async function askAeroProgressEf(period: Period, filter: TypeFilter): Promise<AeroAnswer> {
  try {
    return await getAeroProgressEf(period, filter);
  } catch {
    return { status: "error", headline: null, answer: null, cached: false };
  }
}
