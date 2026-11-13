import { PageLayout } from "@/components/layout/PageLayout";
import { PeriodSelector } from "@/components/period/PeriodSelector";
import { EfCard } from "@/components/progress/EfCard";
import { NoteCard } from "@/components/ui/NoteCard";
import { QuestionSection } from "@/components/ui/QuestionSection";
import { DEFAULT_PERIOD_PRESET } from "@/config";
import { resolvePeriod, toSearchParams } from "@/domain/period";
import { toQueryString, withBack } from "@/domain/query-string";
import { EF_FILTER_PREFIX, resolveTypeFilter } from "@/domain/type-filter";
import { getT } from "@/i18n/server";
import { getLabels } from "@/services/labels.service";
import { getEfSeries } from "@/services/progress.service";

/**
 * Progress page (route "/progress"), a server component. Orchestration only:
 * URL -> period and the EF card's filter (domain) -> data (services, in parallel) -> components.
 * The page is made of questions; for now one, answered by the EF card and Garmin Coach.
 */
export default async function ProgressPage({ searchParams }: PageProps<"/progress">) {
  const query = await searchParams;
  const period = resolvePeriod(query, new Date(), DEFAULT_PERIOD_PRESET);
  const efFilter = resolveTypeFilter(query, EF_FILTER_PREFIX);
  const [efSeries, catalogue] = await Promise.all([getEfSeries(period, efFilter), getLabels()]);
  const t = getT();

  return (
    <PageLayout
      // The "Overview · Progress" links keep the period, not the card's filter.
      nav={{ active: "progress", periodQuery: toSearchParams(period) }}
      header={
        // A new key when the period changes: the selector's state starts again from the URL.
        <PeriodSelector
          key={`${period.preset}:${period.from}:${period.to}`}
          current={period}
          filter={efFilter}
          filterPrefix={EF_FILTER_PREFIX}
        />
      }
    >
      <QuestionSection title={t("progress.question.aerobic")}>
        {/* Chart card 2/3 and Garmin Coach 1/3; stacked under 640 px (sm:). minmax(0, …):
            a column may shrink below its content, the chart then measures the real width. */}
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <EfCard
            series={efSeries}
            period={period}
            filter={efFilter}
            catalogue={catalogue}
            // A run opened from the chart returns here, in the same state (period and filter).
            runLinkQuery={withBack(toQueryString(query), "progress")}
          />
          <NoteCard title={t("coach.name")} text={t("coach.placeholder")} />
        </div>
      </QuestionSection>
    </PageLayout>
  );
}
