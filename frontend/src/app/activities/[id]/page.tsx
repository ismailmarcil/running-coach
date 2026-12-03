import { notFound } from "next/navigation";

import { askAeroActivity } from "@/actions/aero";
import { ActivityAnalysisSection } from "@/components/activity/ActivityAnalysisSection";
import { ActivityCard } from "@/components/activity/ActivityCard";
import { activityTitle } from "@/components/activity/activity-title";
import { RunNeighbours } from "@/components/activity/RunNeighbours";
import { RunTypes } from "@/components/activity/RunTypes";
import { AeroLayer, type AeroPlace } from "@/components/aero/AeroLayer";
import { PageLayout } from "@/components/layout/PageLayout";
import { activityKey } from "@/domain/aero-states";
import { resolveBack, toQueryString } from "@/domain/query-string";
import { getLocale, getT } from "@/i18n/server";
import { getActivity, getActivityNeighbour } from "@/services/activities.service";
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
  const query = await searchParams;
  // "← Overview" or "← Progress", to that page in the same state (domain/query-string.ts).
  const back = resolveBack(query);
  // The page's query as it is: kept by the arrows and by the runs Aero links to.
  const pageQuery = toQueryString(query);
  // All requests start at once: the page waits for the slowest one, not for the sum.
  // The two neighbours (arrows above the card) are asked at the same time as the rest.
  const [detail, analysis, catalogue, previous, next] = await Promise.all([
    getActivity(id),
    getActivityAnalysis(id),
    getLabels(),
    getActivityNeighbour(id, "previous"),
    getActivityNeighbour(id, "next"),
  ]);
  if (detail === null || analysis === null) {
    notFound(); // stops here and renders app/not-found.tsx
  }

  // Aero's place on this page: the whole run, under its header. A run opened from the panel
  // gets this page's query as it is (back and the period of the page of origin): its "←"
  // leads to the same page as this one's.
  const t = getT();
  const activityPlace: AeroPlace = {
    target: "activity",
    ask: askAeroActivity.bind(null, id),
    key: activityKey(id, detail.labels),
    subject: activityTitle(detail.card.name, detail.card.start_time_local, t, getLocale()),
    label: t("aero.ask.activity"),
    runLinkQuery: pageQuery,
  };

  return (
    // Direct arrival (no query): the Overview with its default period, as before.
    <PageLayout back={back}>
      {/* Out of the header block below: Aero's panel does not move the arrows. */}
      <RunNeighbours
        previousId={previous?.id ?? null}
        nextId={next?.id ?? null}
        query={pageQuery}
      />
      {/* A block of its own for the header: AeroLayer gives the direct parent of its target
          card the panel's height, so that what follows (the laps chart) moves down instead of
          going under the panel. Without style: closed, the page is the same. */}
      <div>
        <ActivityCard activity={detail.card} variant="header" />
      </div>
      <RunTypes activityId={id} labels={detail.labels} catalogue={catalogue} />
      <ActivityAnalysisSection laps={detail.laps} analysis={analysis} />
      {/* Aero's drop and panel: out of the flow, they take no room in the page. */}
      <AeroLayer places={[activityPlace]} />
    </PageLayout>
  );
}
