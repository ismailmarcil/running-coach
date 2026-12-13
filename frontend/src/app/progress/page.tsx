import { askAeroProgressEf } from "@/actions/aero";
import { AeroLayer, type AeroPlace } from "@/components/aero/AeroLayer";
import { PageLayout } from "@/components/layout/PageLayout";
import { PeriodSelector } from "@/components/period/PeriodSelector";
import { EfCard } from "@/components/progress/EfCard";
import { HrBandCard } from "@/components/progress/HrBandCard";
import { QuestionSection } from "@/components/ui/QuestionSection";
import { DEFAULT_PERIOD_PRESET } from "@/config";
import { periodFilterKey } from "@/domain/aero-states";
import { formatShortDate } from "@/domain/format";
import { resolvePeriod, toSearchParams } from "@/domain/period";
import { toQueryString, withBack } from "@/domain/query-string";
import { EF_FILTER_PREFIX, HR_BAND_FILTER_PREFIX, resolveTypeFilter } from "@/domain/type-filter";
import { getLocale, getT } from "@/i18n/server";
import { getLabels } from "@/services/labels.service";
import { getEfSeries, getSpeedByHrBand } from "@/services/progress.service";

/**
 * Progress page (route "/progress"), a server component. Orchestration only:
 * URL -> period and each card's filter (domain) -> data (services, in parallel) -> components.
 * The page is made of questions; for now one, answered by the EF card (with Aero) and the
 * "Pace by heart-rate band" card.
 */
export default async function ProgressPage({ searchParams }: PageProps<"/progress">) {
  const query = await searchParams;
  const period = resolvePeriod(query, new Date(), DEFAULT_PERIOD_PRESET);
  const efFilter = resolveTypeFilter(query, EF_FILTER_PREFIX);
  const hrBandFilter = resolveTypeFilter(query, HR_BAND_FILTER_PREFIX);
  // Every filter of the page with its prefix: the period selector and each card's filter
  // write them all back, so that changing one keeps the others.
  const efEntry = { prefix: EF_FILTER_PREFIX, filter: efFilter };
  const hrBandEntry = { prefix: HR_BAND_FILTER_PREFIX, filter: hrBandFilter };
  const [efSeries, hrBand, catalogue] = await Promise.all([
    getEfSeries(period, efFilter),
    getSpeedByHrBand(period, hrBandFilter),
    getLabels(),
  ]);
  const t = getT();
  // A run opened from the chart or from Aero's answer returns here, in the same state.
  const runLinkQuery = withBack(toQueryString(query), "progress");

  // Aero's place on this page: the EF card, asked about its period and its filter.
  // Subtitle of the panel: "Aerobic efficiency (EF) · 12W".
  const locale = getLocale();
  const periodText =
    period.preset === "custom"
      ? t("aero.period.custom", { from: formatShortDate(period.from, locale), to: formatShortDate(period.to, locale) })
      : t(`period.preset.${period.preset}`);
  const efPlace: AeroPlace = {
    target: "progress-ef",
    ask: askAeroProgressEf.bind(null, period, efFilter),
    key: periodFilterKey(period, efFilter),
    subject: t("aero.subject", { card: t("progress.ef.title"), period: periodText }),
    label: t("aero.ask.progressEf"),
    runLinkQuery,
  };

  return (
    <PageLayout
      // The "Overview · Progress" links keep the period, not the cards' filters.
      nav={{ active: "progress", periodQuery: toSearchParams(period) }}
      header={
        // A new key when the period changes: the selector's state starts again from the URL.
        <PeriodSelector
          key={`${period.preset}:${period.from}:${period.to}`}
          current={period}
          filters={[efEntry, hrBandEntry]}
        />
      }
    >
      <QuestionSection title={t("progress.question.aerobic")}>
        <EfCard
          series={efSeries}
          period={period}
          filter={efFilter}
          otherFilters={[hrBandEntry]}
          catalogue={catalogue}
          runLinkQuery={runLinkQuery}
        />
        <HrBandCard
          result={hrBand}
          period={period}
          filter={hrBandFilter}
          otherFilters={[efEntry]}
          catalogue={catalogue}
        />
      </QuestionSection>
      {/* Aero's drop and panel: out of the flow, they take no room in the page. */}
      <AeroLayer places={[efPlace]} />
    </PageLayout>
  );
}
