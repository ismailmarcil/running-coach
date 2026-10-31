import { PageLayout } from "@/components/layout/PageLayout";
import { PeriodSelector } from "@/components/period/PeriodSelector";
import { DEFAULT_PERIOD_PRESET } from "@/config";
import { resolvePeriod } from "@/domain/period";
import { listActivities } from "@/services/activities.service";
import { getWeeks } from "@/services/weeks.service";

/**
 * Overview page (route "/"), a server component. Orchestration only:
 * URL -> period (domain) -> data (services, in parallel) -> components.
 */
export default async function OverviewPage({ searchParams }: PageProps<"/">) {
  const period = resolvePeriod(await searchParams, new Date(), DEFAULT_PERIOD_PRESET);
  const [weeks, activities] = await Promise.all([getWeeks(period), listActivities(period)]);

  return (
    <PageLayout
      header={
        // A new key when the period changes (e.g. browser Back): React then recreates the
        // selector, so its state (date fields) starts again from the URL's period.
        <PeriodSelector key={`${period.preset}:${period.from}:${period.to}`} current={period} />
      }
    >
      {/* TEMPORARY: raw API data, replaced by ActivityGrid (sub-step 5) and WeeklyChart (6). */}
      <pre className="overflow-x-auto text-xs">
        {JSON.stringify({ period, weeks, activities }, null, 2)}
      </pre>
    </PageLayout>
  );
}
