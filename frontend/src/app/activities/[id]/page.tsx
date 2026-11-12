import { notFound } from "next/navigation";

import { ActivityAnalysisSection } from "@/components/activity/ActivityAnalysisSection";
import { ActivityCard } from "@/components/activity/ActivityCard";
import { RunTypes } from "@/components/activity/RunTypes";
import { PageLayout } from "@/components/layout/PageLayout";
import { toQueryString } from "@/domain/query-string";
import { getActivity } from "@/services/activities.service";
import { getActivityAnalysis } from "@/services/analysis.service";
import { getLabels } from "@/services/labels.service";

/**
 * Activity page (route "/activities/[id]"), a server component. Orchestration only:
 * URL id -> data (services) -> components (design.md §7). The URL's query is the Overview's,
 * carried by the card's link: only used for "← Overview", not read here.
 */
export default async function ActivityPage({
  params,
  searchParams,
}: PageProps<"/activities/[id]">) {
  const { id } = await params;
  const overviewQuery = toQueryString(await searchParams);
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
    <PageLayout backHref={overviewQuery === "" ? "/" : `/?${overviewQuery}`}>
      <ActivityCard activity={detail.card} variant="header" />
      <RunTypes activityId={id} labels={detail.labels} catalogue={catalogue} />
      <ActivityAnalysisSection laps={detail.laps} analysis={analysis} />
    </PageLayout>
  );
}
