import { ActivityGrid } from "@/components/activity/ActivityGrid";
import { PageLayout } from "@/components/layout/PageLayout";
import { PeriodSelector } from "@/components/period/PeriodSelector";
import { TypeFilter, TypeFilterTitleSuffix } from "@/components/period/TypeFilter";
import { WeeklyChart } from "@/components/weekly/WeeklyChart";
import { DEFAULT_PERIOD_PRESET } from "@/config";
import { resolvePeriod, toSearchParams } from "@/domain/period";
import { toQueryString } from "@/domain/query-string";
import { resolveTypeFilter } from "@/domain/type-filter";
import { listActivities } from "@/services/activities.service";
import { getLabels } from "@/services/labels.service";
import { getWeeks } from "@/services/weeks.service";

/**
 * Overview page (route "/"), a server component. Orchestration only:
 * URL -> period and type filter (domain) -> data (services, in parallel) -> components.
 */
export default async function OverviewPage({ searchParams }: PageProps<"/">) {
  const query = await searchParams;
  const period = resolvePeriod(query, new Date(), DEFAULT_PERIOD_PRESET);
  const filter = resolveTypeFilter(query);
  const [weeks, activities, catalogue] = await Promise.all([
    getWeeks(period, filter),
    listActivities(period, filter),
    getLabels(),
  ]);

  return (
    <PageLayout
      // The "Overview · Progress" links keep the period, not the type filter.
      nav={{ active: "overview", periodQuery: toSearchParams(period) }}
      header={
        <>
          <TypeFilter current={filter} catalogue={catalogue} period={period} />
          {/* A new key when the period changes (e.g. browser Back): React then recreates the
              selector, so its state (date fields) starts again from the URL's period. */}
          <PeriodSelector
            key={`${period.preset}:${period.from}:${period.to}`}
            current={period}
            filters={[{ prefix: "", filter }]}
          />
        </>
      }
    >
      <WeeklyChart
        weeks={weeks.weeks}
        showFullWeeksNote={period.preset === "custom"}
        titleSuffix={<TypeFilterTitleSuffix filter={filter} catalogue={catalogue} />}
      />
      {/* The cards carry the Overview's query: "← Overview" on the Activity page comes back here */}
      <ActivityGrid activities={activities} linkSearch={toQueryString(query)} />
    </PageLayout>
  );
}
