// Changing the period or the type filter = changing the URL. The page (a server component)
// reads the URL, so Next renders it again on the server: no data is loaded in the browser.
// Both are always written together, so that changing one keeps the other.

import { useRouter } from "next/navigation";

import { toSearchParams, type PeriodChoice } from "@/domain/period";
import { withTypeFilter, type TypeFilter } from "@/domain/type-filter";

/** Returns a function that shows a period with a filter. Browser only (client components). */
export function useOverviewNavigation(): (period: PeriodChoice, filter: TypeFilter) => void {
  const router = useRouter();
  // push, not replace: the browser's Back button returns to the previous period or filter.
  // scroll: false keeps the scroll position when only the period or the filter changes.
  return (period, filter) =>
    router.push(`?${withTypeFilter(toSearchParams(period), filter)}`, { scroll: false });
}
