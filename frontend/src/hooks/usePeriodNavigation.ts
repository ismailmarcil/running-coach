// Changing the period = changing the URL. The page (a server component) reads the URL, so
// Next renders it again on the server with the new period: no data is loaded in the browser.

import { useRouter } from "next/navigation";

import { toSearchParams, type PeriodChoice } from "@/domain/period";

/** Returns a function that shows the chosen period. Browser only (client components). */
export function usePeriodNavigation(): (choice: PeriodChoice) => void {
  const router = useRouter();
  // push, not replace: the browser's Back button returns to the previous period.
  // scroll: false keeps the scroll position when only the period changes.
  return (choice) => router.push(`?${toSearchParams(choice)}`, { scroll: false });
}
