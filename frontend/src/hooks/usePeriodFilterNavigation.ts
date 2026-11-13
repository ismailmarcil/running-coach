// Changing the period or a type filter = changing the URL. The page (a server component)
// reads the URL, so Next renders it again on the server: no data is loaded in the browser.
// Both are always written together, so that changing one keeps the other. Used by the
// Overview (its filter has no prefix) and the Progress page (the EF card's filter, "ef_").

import { useRouter } from "next/navigation";

import { toSearchParams, type PeriodChoice } from "@/domain/period";
import { withTypeFilter, type TypeFilter } from "@/domain/type-filter";

/**
 * Returns a function that shows a period with a filter, the filter's parameters named with
 * `prefix` ("" -> labels, "ef_" -> ef_labels). Browser only (client components).
 */
export function usePeriodFilterNavigation(
  prefix = "",
): (period: PeriodChoice, filter: TypeFilter) => void {
  const router = useRouter();
  // push, not replace: the browser's Back button returns to the previous period or filter.
  // scroll: false keeps the scroll position when only the period or the filter changes.
  return (period, filter) =>
    router.push(`?${withTypeFilter(toSearchParams(period), filter, prefix)}`, { scroll: false });
}
