// Run type filter (F10, design.md §6): the Overview's, and each card's on the Progress page.
// Read from and written to the URL, click on a family header, text of the filter. The header marks are in label-selection.ts,
// shared with the Activity page menu.
// Pure: no React, no fetch, no project import.

/**
 * Labels checked in the filter, and "Unlabelled". "Or" logic, applied by the API: a run
 * passes if it has one of `labels`, or no label at all when `unlabelled` is true.
 * Nothing checked: every run.
 */
export type TypeFilter = {
  labels: string[];
  unlabelled: boolean;
};

/** Nothing checked: every run ("All runs", and what "Clear" goes back to). */
export const EMPTY_TYPE_FILTER: TypeFilter = { labels: [], unlabelled: false };

/**
 * Prefix of the EF card's filter in the URL (Progress page): ?ef_labels=long&ef_unlabelled=true.
 * Each card has its own filter, so each has its own parameters; the Overview's have none.
 */
export const EF_FILTER_PREFIX = "ef_";

/** Prefix of the "Pace by heart-rate band" card's filter (Progress page): ?hr_labels=long. */
export const HR_BAND_FILTER_PREFIX = "hr_";

/**
 * A filter and the prefix of its parameters in the URL: { prefix: "ef_", filter } is written
 * ef_labels=...&ef_unlabelled=true. A page lists all of its filters this way, so that changing
 * the period or one filter writes the others back unchanged.
 */
export type PrefixedFilter = {
  prefix: string;
  filter: TypeFilter;
};

/**
 * ?labels=easy&labels=long&unlabelled=true -> { labels: ["easy", "long"], unlabelled: true }.
 * A repeated parameter gives Next an array, a single one a string, none undefined: all three
 * become an array. Duplicates and empty values are dropped. An unknown code is kept: it is
 * sent to the API and matches no run, it is not an error.
 * `prefix` names the parameters of a card's filter: "ef_" reads ef_labels and ef_unlabelled.
 */
export function resolveTypeFilter(
  searchParams: Record<string, string | string[] | undefined>,
  prefix = "",
): TypeFilter {
  const raw = searchParams[`${prefix}labels`];
  const values = raw === undefined ? [] : Array.isArray(raw) ? raw : [raw];
  return {
    labels: [...new Set(values.filter((value) => value !== ""))],
    unlabelled: searchParams[`${prefix}unlabelled`] === "true",
  };
}

/**
 * `search` (the period's part of the URL, "period=12W") with every filter added, in the
 * order given, each with its own prefix:
 * [{ prefix: "", filter: { labels: ["easy", "long"], unlabelled: true } }] ->
 * "period=12W&labels=easy&labels=long&unlabelled=true".
 * The inverse of resolveTypeFilter, called once per prefix.
 */
export function withTypeFilters(search: string, filters: readonly PrefixedFilter[]): string {
  const params = new URLSearchParams(search);
  for (const { prefix, filter } of filters) {
    for (const label of filter.labels) {
      params.append(`${prefix}labels`, label); // append, not set: one entry per label
    }
    if (filter.unlabelled) {
      params.set(`${prefix}unlabelled`, "true");
    }
  }
  return params.toString();
}

/**
 * Click on the header of `family`: if all its labels are checked, uncheck them all; else
 * check them all. Other labels stay as they are.
 */
export function toggleFamily(
  selected: readonly string[],
  catalogue: readonly { code: string; family: string }[],
  family: string,
): string[] {
  const codes = catalogue.filter((label) => label.family === family).map((label) => label.code);
  if (codes.every((code) => selected.includes(code))) {
    return selected.filter((code) => !codes.includes(code));
  }
  return [...selected, ...codes.filter((code) => !selected.includes(code))];
}

/** Names shown in the filter text before it switches to a count ("4 types"). */
const MAX_NAMES = 3;

/** What the filter text says; the component translates it. */
export type TypeFilterSummary =
  | { kind: "all" } // "All runs"
  | { kind: "names"; labels: string[]; unlabelled: boolean } // "Easy, Long, Unlabelled"
  | { kind: "count"; count: number }; // "4 types"

/**
 * Text of the filter: nothing checked -> all runs; up to 3 checked -> their names
 * ("Unlabelled" counts as one, and comes last); more -> how many.
 * `labels` must already be in catalogue order (label-selection.ts, inCatalogueOrder).
 */
export function summarizeTypeFilter(labels: readonly string[], unlabelled: boolean): TypeFilterSummary {
  const count = labels.length + (unlabelled ? 1 : 0);
  if (count === 0) {
    return { kind: "all" };
  }
  if (count <= MAX_NAMES) {
    return { kind: "names", labels: [...labels], unlabelled };
  }
  return { kind: "count", count };
}
