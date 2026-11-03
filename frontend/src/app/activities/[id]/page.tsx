import { notFound } from "next/navigation";

import { ActivityCard } from "@/components/activity/ActivityCard";
import { PageLayout } from "@/components/layout/PageLayout";
import { getActivity } from "@/services/activities.service";

/**
 * Activity page (route "/activities/[id]"), a server component. Orchestration only:
 * URL id -> data (service) -> components. The laps chart comes next (design.md §7).
 */
export default async function ActivityPage({ params }: PageProps<"/activities/[id]">) {
  const { id } = await params;
  const detail = await getActivity(id);
  if (detail === null) {
    notFound(); // stops here and renders app/not-found.tsx
  }

  return (
    <PageLayout showBackLink>
      <ActivityCard activity={detail.card} variant="header" />
    </PageLayout>
  );
}
