import { notFound } from "next/navigation";

import { ActivityAnalysisSection } from "@/components/activity/ActivityAnalysisSection";
import { ActivityCard } from "@/components/activity/ActivityCard";
import { PageLayout } from "@/components/layout/PageLayout";
import { getActivity } from "@/services/activities.service";
import { getActivityAnalysis } from "@/services/analysis.service";

/**
 * Activity page (route "/activities/[id]"), a server component. Orchestration only:
 * URL id -> data (services) -> components (design.md §7).
 */
export default async function ActivityPage({ params }: PageProps<"/activities/[id]">) {
  const { id } = await params;
  // Both requests start at once: the page waits for the slower one, not for the sum.
  const [detail, analysis] = await Promise.all([getActivity(id), getActivityAnalysis(id)]);
  if (detail === null || analysis === null) {
    notFound(); // stops here and renders app/not-found.tsx
  }

  return (
    <PageLayout showBackLink>
      <ActivityCard activity={detail.card} variant="header" />
      <ActivityAnalysisSection laps={detail.laps} analysis={analysis} />
    </PageLayout>
  );
}
