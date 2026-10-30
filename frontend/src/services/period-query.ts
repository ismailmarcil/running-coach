// Shared by the services whose API route takes a period (/api/weeks, /api/activities).

import type { Period } from "@/domain/period";
import type { Query } from "@/lib/api/client";

/** Query parameters of a period, as the API expects them: ?from=YYYY-MM-DD&to=YYYY-MM-DD. */
export function toPeriodQuery(period: Period): Query {
  return { from: period.from, to: period.to };
}
