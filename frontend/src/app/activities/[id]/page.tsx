import { notFound } from "next/navigation";

import { ActivityAnalysisSection } from "@/components/activity/ActivityAnalysisSection";
import { ActivityCard } from "@/components/activity/ActivityCard";
import { RunTypes } from "@/components/activity/RunTypes";
import { PageLayout } from "@/components/layout/PageLayout";
import { resolveBack } from "@/domain/query-string";
import { getActivity } from "@/services/activities.service";
import { getActivityAnalysis } from "@/services/analysis.service";
import { getLabels } from "@/services/labels.service";

/**
 * Activity page (route "/activities/[id]"), a server component. Orchestration only:
 * URL id -> data (services) -> components (design.md §7). The URL's query is the one of the
 * page that opened the run (Overview, or Progress with back=progress): only used for the "←"
 * link, not read here.
 */
export default async function ActivityPage({
  params,
  searchParams,
}: PageProps<"/activities/[id]">) {
  const { id } = await params;
  // "← Overview" or "← Progress", to that page in the same state (domain/query-string.ts).
  const back = resolveBack(await searchParams);
  // All requests start at once: the page waits for the slowest one, not for the sum.
  const [detail, analysis, catalogue] = await Promise.all([
    getActivity(id),
    getActivityAnalysis(id),
    getLabels(),
  ]);
  if (detail === null || analysis === null) {
    notFound(); // stops here and renders app/not-found.tsx
  }

  return (
    // Direct arrival (no query): the Overview with its default period, as before.
    <PageLayout back={back}>
      <ActivityCard activity={detail.card} variant="header" />
      <RunTypes activityId={id} labels={detail.labels} catalogue={catalogue} />
      <ActivityAnalysisSection laps={detail.laps} analysis={analysis} />
    </PageLayout>
  );
}
