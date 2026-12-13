// Shared by the services whose API route takes a period and the run type filter
// (/api/weeks, /api/activities, /api/analysis/ef, /api/analysis/speed-by-hr-band).

import type { Period } from "@/domain/period";
import type { TypeFilter } from "@/domain/type-filter";
import type { Query } from "@/lib/api/client";

/**
 * Query parameters of a period and a filter, as the API expects them:
 * ?from=YYYY-MM-DD&to=YYYY-MM-DD&labels=easy&labels=long&unlabelled=true.
 * `unlabelled` is only sent when true (the API's default is false).
 */
export function toPeriodFilterQuery(period: Period, filter: TypeFilter): Query {
  return {
    from: period.from,
    to: period.to,
    labels: filter.labels,
    unlabelled: filter.unlabelled ? "true" : undefined,
  };
}
