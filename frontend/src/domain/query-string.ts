// URL search params of a page, written back as a query string, unchanged: the query of the
// page that opened a run travels to the Activity page and back ("←" returns to the same state).
// Pure: no React, no fetch, no project import.

/** URL search params, as Next gives them to a page (a repeated param gives an array). */
type SearchParams = Record<string, string | string[] | undefined>;

/** The pages with the "Overview · Progress" links; a run opened from one of them returns to it. */
export type TopPage = "overview" | "progress";

/** Path of each top page. */
const TOP_PAGE_PATH: Record<TopPage, string> = { overview: "/", progress: "/progress" };

/** Parameter that tells the Activity page where it was opened from (absent: the Overview). */
const BACK = "back";

/**
 * { period: "12W", labels: ["a", "b"] } -> "period=12W&labels=a&labels=b".
 * Search params as Next gives them to a page: a repeated parameter is an array, an absent
 * one is undefined (left out). Nothing is checked: the receiving page reads them again.
 * No parameter -> "".
 */
export function toQueryString(searchParams: SearchParams): string {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(searchParams)) {
    if (typeof value === "string") {
      params.append(name, value);
    } else if (value !== undefined) {
      for (const item of value) {
        params.append(name, item); // one entry per value, in the same order
      }
    }
  }
  return params.toString();
}

/** Link to a top page with a query: ("progress", "period=4W") -> "/progress?period=4W"; "" -> "/progress". */
export function pageHref(page: TopPage, query: string): string {
  const path = TOP_PAGE_PATH[page];
  return query === "" ? path : `${path}?${query}`;
}

/**
 * Link to a run with a query, kept as it is: (27, "period=4W&back=progress")
 * -> "/activities/27?period=4W&back=progress"; (27, "") -> "/activities/27".
 */
export function activityHref(id: number, query: string): string {
  const path = `/activities/${id}`;
  return query === "" ? path : `${path}?${query}`;
}

/**
 * Query of the run links of a page: its own query plus back=<page>, so that the Activity page
 * knows where to return. "period=12W&ef_labels=long" -> "period=12W&ef_labels=long&back=progress".
 * A distinct name: it never collides with the period (period, from, to) or a filter.
 */
export function withBack(query: string, page: TopPage): string {
  const params = new URLSearchParams(query);
  params.set(BACK, page);
  return params.toString();
}

/**
 * Where the "←" link of the Activity page goes: the page named by `back` (absent or unknown:
 * the Overview), with the rest of the query unchanged, `back` removed.
 * { back: "progress", period: "custom", from: "2026-10-01", to: "2026-10-31" }
 * -> { page: "progress", href: "/progress?period=custom&from=2026-10-01&to=2026-10-31" }.
 */
export function resolveBack(searchParams: SearchParams): { page: TopPage; href: string } {
  const page: TopPage = searchParams[BACK] === "progress" ? "progress" : "overview";
  const rest = Object.fromEntries(Object.entries(searchParams).filter(([name]) => name !== BACK));
  return { page, href: pageHref(page, toQueryString(rest)) };
}
