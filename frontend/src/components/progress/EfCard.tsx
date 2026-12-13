"use client"; // opens the "i" panel and shows the trend while the % is hovered: runs in the browser

// "Aerobic efficiency (EF)" card of the Progress page (spec: Progress page, science.md §9).
// Title line: title, "i" button (explanation panel), the card's own type filter; on the right
// the change over the period and the number of runs. Then the chart and its legend, or the
// empty states. Every number is the API's: the front only chooses which message to show.

import { useState } from "react";

import { TypeFilter } from "@/components/period/TypeFilter";
import { EfChart } from "@/components/progress/EfChart";
import { Card } from "@/components/ui/Card";
import { StateMessage } from "@/components/ui/StateMessage";
import { formatCount, formatSignedPercent } from "@/domain/format";
import type { Period } from "@/domain/period";
import {
  EF_FILTER_PREFIX,
  type PrefixedFilter,
  type TypeFilter as TypeFilterValue,
} from "@/domain/type-filter";
import { useRevealOnHover } from "@/hooks/useRevealOnHover";
import { useLocale, useT } from "@/hooks/useT";
import type { EfSeries, Label, LabelFamily } from "@/lib/api/types";

/** The EF only uses aerobic runs (science.md §3): its filter greys the non-aerobic family. */
const DISABLED_FAMILIES: LabelFamily[] = ["non_aerobic"];

/** id of the explanation panel, named by the "i" button (aria-controls). */
const INFO_ID = "ef-card-info";

type EfCardProps = {
  series: EfSeries;
  /** Period read from the URL: the chart's x axis, kept when the filter changes. */
  period: Period;
  /** The card's filter, read from the URL (ef_labels, ef_unlabelled). */
  filter: TypeFilterValue;
  /** The page's other filters (the other cards'): kept when this one changes. */
  otherFilters: PrefixedFilter[];
  catalogue: Label[];
  /** Query of the run links (period, filters and back=progress). */
  runLinkQuery: string;
};

export function EfCard({ series, period, filter, otherFilters, catalogue, runLinkQuery }: EfCardProps) {
  const t = useT();
  const locale = useLocale();
  const [infoOpen, setInfoOpen] = useState(false);
  // The % reveals the trend line: hover (mouse), tap (touch, a second tap hides it), focus.
  const reveal = useRevealOnHover<"change">();
  const showTrend = reveal.revealed === "change";

  return (
    // data-aero-target, data-aero-title: the anchors Aero looks for in the page (design.md §9.4).
    <Card className="p-3.5" data-aero-target="progress-ef">
      {/* relative: the filter's menu opens under this whole line (room on a phone) */}
      <div className="relative mb-1 flex items-start justify-between gap-2.5">
        <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs text-secondary">
          <span data-aero-title>{t("progress.ef.title")}</span>
          <button
            type="button"
            aria-expanded={infoOpen}
            aria-controls={INFO_ID}
            aria-label={t("progress.ef.infoLabel")}
            onClick={() => setInfoOpen((open) => !open)}
            // size-4: a 16 px circle; leading-none centers the letter vertically
            className={`inline-flex size-4 items-center justify-center rounded-full border-[0.5px] text-[10px] leading-none italic ${
              infoOpen ? "border-accent bg-accent-soft text-text" : "border-secondary text-secondary"
            }`}
          >
            {t("progress.ef.infoButton")}
          </button>
          <span aria-hidden>·</span>
          <TypeFilter
            current={filter}
            catalogue={catalogue}
            period={period}
            placement="card"
            prefix={EF_FILTER_PREFIX}
            otherFilters={otherFilters}
            disabledFamilies={DISABLED_FAMILIES}
            note={t("filter.aerobicOnly")}
          />
        </div>
        {series.change_pct !== null && (
          <div
            {...reveal.handlersFor("change")}
            tabIndex={0} // reachable with Tab: the focus reveals the trend too
            className={`-mx-1 -my-0.5 shrink-0 cursor-default rounded-md px-1 py-0.5 text-right ${
              showTrend ? "bg-accent-soft" : ""
            }`}
          >
            <div className="text-[15px] font-medium text-text tabular-nums">
              {formatSignedPercent(series.change_pct, locale)}
            </div>
            <div className="text-xs text-secondary">
              {t("progress.ef.overPeriod", { count: formatCount(series.eligible_count, locale) })}
            </div>
          </div>
        )}
      </div>

      {infoOpen && (
        <div
          id={INFO_ID}
          className="mt-1.5 mb-2 flex flex-col gap-1 border-y-[0.5px] border-line py-2 text-xs leading-normal text-secondary"
        >
          <p>{t("progress.ef.info.what")}</p>
          <p>{t("progress.ef.info.noise")}</p>
          <p>{t("progress.ef.info.change")}</p>
        </div>
      )}

      <EfCardBody series={series} period={period} showTrend={showTrend} runLinkQuery={runLinkQuery} />
    </Card>
  );
}

type EfCardBodyProps = {
  series: EfSeries;
  period: Period;
  showTrend: boolean;
  runLinkQuery: string;
};

/** The chart and its legend, or the message of an empty state. */
function EfCardBody({ series, period, showTrend, runLinkQuery }: EfCardBodyProps) {
  const t = useT();
  const locale = useLocale();

  if (series.run_count === 0) {
    return <StateMessage message={t("activities.empty")} />; // no run at all in the period
  }
  if (series.points.length === 0) {
    // Runs, but none eligible: say how many, and how to include them.
    const count = formatCount(series.run_count, locale);
    return (
      <div className="flex h-[150px] flex-col items-center justify-center gap-1 text-center">
        <p className="text-[13px] text-secondary">
          {series.run_count === 1
            ? t("progress.ef.noneEligible.one")
            : t("progress.ef.noneEligible.other", { count })}
        </p>
        <p className="text-xs text-secondary">{t("progress.ef.labelHint")}</p>
      </div>
    );
  }

  return (
    <>
      <EfChart
        points={series.points}
        trendLine={series.trend_line}
        period={period}
        showTrend={showTrend}
        runLinkQuery={runLinkQuery}
      />
      <Legend hasTrend={series.trend_line !== null} showTrend={showTrend} />
      {series.trend_line === null && <NoTrendMessage series={series} />}
    </>
  );
}

/**
 * Why there is no trend line, from the API's own counts and thresholds: too few eligible runs
 * ("3 of 5", and how to include more), or enough runs over too short a span.
 */
function NoTrendMessage({ series }: { series: EfSeries }) {
  const t = useT();
  const locale = useLocale();
  if (series.eligible_count < series.min_runs_for_trend) {
    return (
      <div className="mt-1">
        <p className="text-[13px] text-secondary">
          {t("progress.ef.fewRuns", {
            count: formatCount(series.eligible_count, locale),
            min: formatCount(series.min_runs_for_trend, locale),
          })}
        </p>
        <p className="mt-0.5 text-xs text-secondary">{t("progress.ef.labelHint")}</p>
      </div>
    );
  }
  return (
    <p className="mt-1 text-[13px] text-secondary">
      {t("progress.ef.shortSpan", { days: formatCount(series.min_trend_span_days, locale) })}
    </p>
  );
}

type LegendProps = {
  /** The series has an overall trend line. */
  hasTrend: boolean;
  /** The trend line is shown: its legend item appears with it. */
  showTrend: boolean;
};

/** One run (filled point), 4-week average (neutral line), overall trend (dashed, on demand). */
function Legend({ hasTrend, showTrend }: LegendProps) {
  const t = useT();
  const item = "inline-flex items-center gap-1.5";
  return (
    <div className="mt-0.5 flex flex-wrap gap-x-3.5 gap-y-1 text-[11px] text-muted">
      <span className={item}>
        <span className="inline-block size-2 rounded-full bg-accent" />
        {t("progress.ef.legend.run")}
      </span>
      <span className={item}>
        <span className="inline-block w-[18px] border-t-2 border-secondary" />
        {t("progress.ef.legend.average")}
      </span>
      {hasTrend && (
        <span
          className={`${item} transition-opacity duration-150 ${showTrend ? "opacity-100" : "opacity-0"}`}
        >
          <span className="inline-block w-[18px] border-t-[1.5px] border-dashed border-muted" />
          {t("progress.ef.legend.trend")}
        </span>
      )}
    </div>
  );
}
