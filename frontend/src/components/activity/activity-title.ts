// Title of a run, as its header shows it: the name given in Garmin Connect, else
// "Run on Oct 26". No "use client" and no server-only import: the translation function and
// the language are parameters, so it works with getT() (server) as with useT() (client).

import { formatShortDate } from "@/domain/format";
import type { TranslateFn } from "@/i18n/translate";
import type { Activity } from "@/lib/api/types";

/** The run's name, or the fallback title built from its local date. */
export function activityTitle(
  activity: Pick<Activity, "name" | "start_time_local">,
  t: TranslateFn,
  locale: string,
): string {
  return activity.name ?? t("activity.defaultName", { date: formatShortDate(activity.start_time_local, locale) });
}
