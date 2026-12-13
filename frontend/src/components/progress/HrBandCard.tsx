"use client"; // opens the "i" panel: runs in the browser

// "Pace by heart-rate band" card of the Progress page (design.md §8, science.md §14), under
// the EF card. Title line: title, "i" button (explanation panel), the card's own type filter
// (every family usable); on the right, with a chart only, the number of runs. Then the chart
// and its legend, or the message of an empty state. The card is as wide as its content and
// stays on the left. Every number is the API's: the front only chooses which message to show.
// No Aero on this card (no data-aero-* attribute).

import { useState } from "react";

import { TypeFilter } from "@/components/period/TypeFilter";
import { HrBandChart } from "@/components/progress/HrBandChart";
import { Card } from "@/components/ui/Card";
import { formatCount } from "@/domain/format";
import type { Period } from "@/domain/period";
import {
  HR_BAND_FILTER_PREFIX,
  type PrefixedFilter,
  type TypeFilter as TypeFilterValue,
} from "@/domain/type-filter";
import { useLocale, useT } from "@/hooks/useT";
import type { Label, SpeedByHrBandResult } from "@/lib/api/types";

/** id of the explanation panel, named by the "i" button (aria-controls). */
const INFO_ID = "hr-band-card-info";

type HrBandCardProps = {
  result: SpeedByHrBandResult;
  /** Period read from the URL: kept when the filter changes. */
  period: Period;
  /** The card's filter, read from the URL (hr_labels, hr_unlabelled). */
  filter: TypeFilterValue;
  /** The page's other filters (the EF card's): kept when this one changes. */
  otherFilters: PrefixedFilter[];
  catalogue: Label[];
};

export function HrBandCard({ result, period, filter, otherFilters, catalogue }: HrBandCardProps) {
  const t = useT();
  const locale = useLocale();
  const [infoOpen, setInfoOpen] = useState(false);
  const hasChart = result.status === "ok";

  return (
    // w-fit: as wide as its content (the chart's columns), at least 420 px or the whole
    // column if narrower, at most the column; self-start keeps it on the left of the section.
    <Card className="w-fit max-w-full min-w-[min(100%,420px)] self-start p-3.5">
      {/* relative: the filter's menu opens under this whole line (room on a phone) */}
      <div className="relative mb-1 flex items-start justify-between gap-2.5">
        <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs text-secondary">
          <span>{t("progress.hrBand.title")}</span>
          <button
            type="button"
            aria-expanded={infoOpen}
            aria-controls={INFO_ID}
            aria-label={t("progress.hrBand.infoLabel")}
            onClick={() => setInfoOpen((open) => !open)}
            className={`inline-flex size-4 items-center justify-center rounded-full border-[0.5px] text-[10px] leading-none italic ${
              infoOpen ? "border-accent bg-accent-soft text-text" : "border-secondary text-secondary"
            }`}
          >
            {t("progress.hrBand.infoButton")}
          </button>
          <span aria-hidden>·</span>
          <TypeFilter
            current={filter}
            catalogue={catalogue}
            period={period}
            placement="card"
            prefix={HR_BAND_FILTER_PREFIX}
            otherFilters={otherFilters}
          />
        </div>
        {hasChart && (
          <div className="shrink-0 text-right text-xs text-secondary">
            {t(
              result.runs_count === 1
                ? "progress.hrBand.overPeriod.one"
                : "progress.hrBand.overPeriod.other",
              { count: formatCount(result.runs_count, locale) },
            )}
          </div>
        )}
      </div>

      {infoOpen && (
        <div
          id={INFO_ID}
          className="mt-1.5 mb-2 flex flex-col gap-1 border-y-[0.5px] border-line py-2 text-xs leading-normal text-secondary"
        >
          <p>{t("progress.hrBand.info.what")}</p>
          <p>{t("progress.hrBand.info.range")}</p>
          <p>{t("progress.hrBand.info.noise")}</p>
        </div>
      )}

      <HrBandCardBody result={result} />
    </Card>
  );
}

/** The chart and its legend, or the message of an empty state (status from the API). */
function HrBandCardBody({ result }: { result: SpeedByHrBandResult }) {
  const t = useT();
  const locale = useLocale();

  switch (result.status) {
    case "hr_max_unknown":
      return <BodyMessage message={t("progress.hrBand.state.hrMaxUnknown")} />;
    case "no_steady_stretch": {
      // How many runs were looked at: none, one, or several without a stretch.
      const count = result.period_runs_count;
      const message =
        count === 0
          ? t("activities.empty")
          : count === 1
            ? t("progress.hrBand.state.noStretch.one")
            : t("progress.hrBand.state.noStretch.other", { count: formatCount(count, locale) });
      return <BodyMessage message={message} />;
    }
    case "ok":
      return (
        <>
          <HrBandChart bands={result.bands} minRunsPerBand={result.min_runs_per_band} />
          <Legend result={result} />
        </>
      );
  }
}

/** A centered 13 px message, at least 150 px high, in place of the chart. */
function BodyMessage({ message }: { message: string }) {
  return (
    <div className="flex min-h-[150px] items-center justify-center px-5 text-center text-[13px] text-secondary">
      {message}
    </div>
  );
}

/** Typical range (line and caps), mean pace (dot), and on the right the HR max used. */
function Legend({ result }: { result: SpeedByHrBandResult }) {
  const t = useT();
  const locale = useLocale();
  const item = "inline-flex items-center gap-1.5";
  return (
    <div className="mt-1 flex flex-wrap items-center gap-x-3.5 gap-y-1 text-[11px] text-muted">
      <span className={item}>
        <svg width={12} height={14} aria-hidden className="stroke-accent" strokeWidth={1.25}>
          <line x1={6} x2={6} y1={1} y2={13} strokeLinecap="round" />
          <line x1={3} x2={9} y1={1} y2={1} />
          <line x1={3} x2={9} y1={13} y2={13} />
        </svg>
        {t("progress.hrBand.legend.range")}
      </span>
      <span className={item}>
        <span className="inline-block size-2.5 rounded-full bg-accent" />
        {t("progress.hrBand.legend.mean")}
      </span>
      {result.hr_max_bpm !== null && result.hr_max_source !== null && (
        // ml-auto: pushed to the right end of the line.
        <span className="ml-auto">
          {t("progress.hrBand.hrMax", {
            bpm: formatCount(result.hr_max_bpm, locale),
            source: t(`progress.hrBand.hrMax.source.${result.hr_max_source}`),
          })}
        </span>
      )}
    </div>
  );
}
