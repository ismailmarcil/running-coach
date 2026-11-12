// URL search params of a page, written back as a query string, unchanged: the Overview's
// query travels to the Activity page and back ("← Overview" returns to the same state).
// Pure: no React, no fetch, no project import.

/**
 * { period: "12W", labels: ["a", "b"] } -> "period=12W&labels=a&labels=b".
 * Search params as Next gives them to a page: a repeated parameter is an array, an absent
 * one is undefined (left out). Nothing is checked: the receiving page reads them again.
 * No parameter -> "".
 */
export function toQueryString(searchParams: Record<string, string | string[] | undefined>): string {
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
