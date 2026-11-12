// Runs of the period (design.md §6): two cards per row, one under 640 px, newest first
// (the API order, kept as is). A short message when the period has no run.

import { ActivityCard } from "@/components/activity/ActivityCard";
import { StateMessage } from "@/components/ui/StateMessage";
import { getT } from "@/i18n/server";
import type { Activity } from "@/lib/api/types";

type ActivityGridProps = {
  activities: Activity[];
  /** Query of the Overview, passed to each card's link (see ActivityCard). */
  linkSearch?: string;
};

export function ActivityGrid({ activities, linkSearch }: ActivityGridProps) {
  if (activities.length === 0) {
    const t = getT();
    return <StateMessage message={t("activities.empty")} />;
  }
  return (
    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
      {activities.map((activity) => (
        <ActivityCard key={activity.id} activity={activity} linkSearch={linkSearch} />
      ))}
    </div>
  );
}
