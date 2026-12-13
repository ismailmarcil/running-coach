// Changing the period or a type filter = changing the URL. The page (a server component)
// reads the URL, so Next renders it again on the server: no data is loaded in the browser.
// The period and every filter of the page are always written together, so that changing one
// keeps the others. Used by the Overview (one filter, without prefix) and the Progress page
// (one filter per card: "ef_", "hr_").

import { useRouter } from "next/navigation";

import { toSearchParams, type PeriodChoice } from "@/domain/period";
import { withTypeFilters, type PrefixedFilter } from "@/domain/type-filter";

/**
 * Returns a function that shows a period with all the filters of the page, each written with
 * its own prefix ("" -> labels, "ef_" -> ef_labels). Browser only (client components).
 */
export function usePeriodFilterNavigation(): (
  period: PeriodChoice,
  filters: readonly PrefixedFilter[],
) => void {
  const router = useRouter();
  // push, not replace: the browser's Back button returns to the previous period or filter.
  // scroll: false keeps the scroll position when only the period or a filter changes.
  return (period, filters) =>
    router.push(`?${withTypeFilters(toSearchParams(period), filters)}`, { scroll: false });
}
