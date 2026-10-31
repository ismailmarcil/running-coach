// Period of the Overview page: URL search params -> local calendar dates sent to the API.
// Pure: no React, no fetch, no project import. "Today" and the default preset are parameters.

/** Fixed periods of the selector: whole weeks (Monday to Sunday) ending with the current week. */
const PRESET_WEEKS = { "4W": 4, "12W": 12, "6M": 26, "1Y": 52 } as const;

/** A fixed period ("4W"...) or "custom" (two dates chosen by the user). */
export type FixedPreset = keyof typeof PRESET_WEEKS;
export type Preset = FixedPreset | "custom";

/** Fixed presets in display order, for the selector. */
export const FIXED_PRESETS = Object.keys(PRESET_WEEKS) as FixedPreset[];

/** A range of local calendar dates, both included, as "YYYY-MM-DD" strings. */
export type Period = {
  preset: Preset;
  from: string;
  to: string;
};

/** URL search params, as Next gives them to a page (a repeated param gives an array). */
export type SearchParams = Record<string, string | string[] | undefined>;

/**
 * ?period=12W -> the 12 weeks ending with the current one, up to today.
 * ?period=custom&from=YYYY-MM-DD&to=YYYY-MM-DD -> those two dates.
 * Anything missing or invalid -> `defaultPreset`: a hand-edited URL never breaks the page.
 */
export function resolvePeriod(
  searchParams: SearchParams,
  today: Date,
  defaultPreset: FixedPreset,
): Period {
  const preset = single(searchParams.period);
  if (preset === "custom") {
    const from = single(searchParams.from);
    const to = single(searchParams.to);
    if (from !== undefined && to !== undefined && isIsoDate(from) && isIsoDate(to) && from <= to) {
      return { preset: "custom", from, to };
    }
  } else if (preset !== undefined && preset in PRESET_WEEKS) {
    return fixedPeriod(preset as FixedPreset, today);
  }
  return fixedPeriod(defaultPreset, today);
}

/** What the user picks in the selector: a fixed preset, or two dates. */
export type PeriodChoice = { preset: FixedPreset } | { preset: "custom"; from: string; to: string };

/** URL search params of a choice ("period=4W"...): the inverse of resolvePeriod. */
export function toSearchParams(choice: PeriodChoice): string {
  const params = new URLSearchParams({ period: choice.preset });
  if (choice.preset === "custom") {
    params.set("from", choice.from);
    params.set("to", choice.to);
  }
  return params.toString();
}

/** `from` = Monday of the first week, `to` = today. */
function fixedPeriod(preset: FixedPreset, today: Date): Period {
  // Calendar arithmetic on a UTC midnight date: no DST hour can shift the day.
  const day = new Date(Date.UTC(today.getFullYear(), today.getMonth(), today.getDate()));
  const daysSinceMonday = (day.getUTCDay() + 6) % 7; // getUTCDay(): Sunday = 0 ... Saturday = 6
  const firstMonday = addDays(day, -daysSinceMonday - 7 * (PRESET_WEEKS[preset] - 1));
  return { preset, from: toIsoDate(firstMonday), to: toIsoDate(day) };
}

function addDays(date: Date, days: number): Date {
  return new Date(date.getTime() + days * 24 * 60 * 60 * 1000);
}

/** UTC midnight date -> "YYYY-MM-DD". */
function toIsoDate(date: Date): string {
  return date.toISOString().slice(0, 10);
}

/** "2026-10-26" is valid; "2026-02-30", "26/10/2026" or "abc" are not. */
function isIsoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return false;
  }
  const [year, month, day] = value.split("-").map(Number);
  // Date.UTC rolls an impossible day over (Feb 30 -> Mar 2): the round trip catches it.
  return toIsoDate(new Date(Date.UTC(year, month - 1, day))) === value;
}

/** A search param used once; a repeated one (?period=4W&period=1Y) counts as invalid. */
function single(value: string | string[] | undefined): string | undefined {
  return typeof value === "string" ? value : undefined;
}
