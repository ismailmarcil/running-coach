// Title of a run, as its header shows it: the name given in Garmin Connect, else
// "Run on Oct 26". Shared by the run's card, the Activity page (Aero's subject) and the EF
// chart's tooltip. It takes the two values, not a run: the EF point has a local date, the
// card a local start time, and both format to the same short date. No "use client" and no
// server-only import: the translation function and the language are parameters, so it works
// with getT() (server) as with useT() (client).

import { formatShortDate } from "@/domain/format";
import type { TranslateFn } from "@/i18n/translate";

/** The run's name, or the fallback title built from its local date ("YYYY-MM-DD", or a local date-time). */
export function activityTitle(
  name: string | null,
  localDate: string,
  t: TranslateFn,
  locale: string,
): string {
  return name ?? t("activity.defaultName", { date: formatShortDate(localDate, locale) });
}
