// One run (design.md §5): date, name (Garmin Connect, else "Run on Oct 26"), then distance, time, pace and average HR.
// Two variants of the same card:
// - "list" (Overview): the whole card links to the run's page, values in a 2 × 2 grid;
// - "header" (Activity page): date and time, larger title, the 4 values on one line, no link.
// Server component: a link needs no JavaScript. Values are shown as the API returns them,
// only formatted.

import Link from "next/link";

import { activityTitle } from "@/components/activity/activity-title";
import { Card } from "@/components/ui/Card";
import { Stat } from "@/components/ui/Stat";
import {
  formatDate,
  formatDateTime,
  formatDistance,
  formatDuration,
  formatHeartRate,
  formatPace,
} from "@/domain/format";
import { activityHref } from "@/domain/query-string";
import { getLocale, getT } from "@/i18n/server";
import type { Activity } from "@/lib/api/types";

type ActivityCardProps = {
  activity: Activity;
  variant?: "list" | "header";
  /**
   * List variant: query of the Overview ("period=12W&labels=easy"), added to the link so that
   * the Activity page can link back to the same Overview. "" or absent: no query.
   */
  linkSearch?: string;
};

export function ActivityCard({ activity, variant = "list", linkSearch = "" }: ActivityCardProps) {
  const t = getT();
  const locale = getLocale();
  const isHeader = variant === "header";
  const card = (
    // Header only: data-aero-target and data-aero-title, the anchors of Aero on the Activity
    // page (the run as a whole is what Aero analyses). The list variant has none.
    <Card className="px-3.5 py-3" data-aero-target={isHeader ? "activity" : undefined}>
      <div className="text-xs text-secondary">
        {isHeader
          ? formatDateTime(activity.start_time_local, locale)
          : formatDate(activity.start_time_local, locale)}
      </div>
      <h2 className={`mt-0.5 mb-2 font-medium ${isHeader ? "text-lg" : "text-sm"}`}>
        <span data-aero-title={isHeader ? "" : undefined}>
          {activityTitle(activity.name, activity.start_time_local, t, locale)}
        </span>
      </h2>
      {/* sm: from 640 px wide; below, the header keeps the 2 × 2 grid */}
      <div className={`grid grid-cols-2 gap-1.5 ${isHeader ? "sm:grid-cols-4" : ""}`}>
        <Stat label={t("activity.distance")} value={formatDistance(activity.distance_m, locale)} />
        <Stat label={t("activity.time")} value={formatDuration(activity.duration_s, locale)} />
        <Stat label={t("activity.pace")} value={formatPace(activity.avg_pace_s_per_km, locale)} />
        <Stat label={t("activity.avgHr")} value={formatHeartRate(activity.avg_hr, locale)} />
      </div>
    </Card>
  );

  if (isHeader) {
    return card;
  }
  return (
    // block: a link is inline by default; as a block it fills its grid cell like the card
    <Link
      href={activityHref(activity.id, linkSearch)}
      className="block"
    >
      {card}
    </Link>
  );
}
