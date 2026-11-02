// One run in the list (design.md §5): date, title, then distance, time, pace and average HR.
// The whole card links to the run's page. Server component: a link needs no JavaScript.
// Values are shown as the API returns them, only formatted.

import Link from "next/link";

import { Card } from "@/components/ui/Card";
import { Stat } from "@/components/ui/Stat";
import {
  formatDate,
  formatDistance,
  formatDuration,
  formatHeartRate,
  formatPace,
} from "@/domain/format";
import { getLocale, getT } from "@/i18n/server";
import type { Activity } from "@/lib/api/types";

type ActivityCardProps = {
  activity: Activity;
};

export function ActivityCard({ activity }: ActivityCardProps) {
  const t = getT();
  const locale = getLocale();
  return (
    // block: a link is inline by default; as a block it fills its grid cell like the card
    <Link href={`/activities/${activity.id}`} className="block">
      <Card className="px-3.5 py-3">
        <div className="text-xs text-secondary">{formatDate(activity.start_time_local, locale)}</div>
        <h2 className="mt-0.5 mb-2 text-sm font-medium">{activity.title}</h2>
        <div className="grid grid-cols-2 gap-1.5">
          <Stat label={t("activity.distance")} value={formatDistance(activity.distance_m, locale)} />
          <Stat label={t("activity.time")} value={formatDuration(activity.duration_s, locale)} />
          <Stat label={t("activity.pace")} value={formatPace(activity.avg_pace_s_per_km, locale)} />
          <Stat label={t("activity.avgHr")} value={formatHeartRate(activity.avg_hr, locale)} />
        </div>
      </Card>
    </Link>
  );
}
