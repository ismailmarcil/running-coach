"use client"; // the cards react to the user (hover, tap, focus), so they run in the browser

// EF and decoupling of one run, under the laps chart (design.md §7.1). Three cases:
// - analysable: two cards, value and interpretation always visible, detail when revealed;
// - EF without decoupling (not_enough_laps): EF card, decoupling card "not available";
// - not analysable: no cards, one light line with the reason.
// Values, verdict, reasons and flags come from the API: they are only formatted and translated.

import type { ReactNode } from "react";

import { Card } from "@/components/ui/Card";
import { formatEf, formatList, formatPercent } from "@/domain/format";
import type { RevealHandlers } from "@/hooks/useRevealOnHover";
import { useLocale, useT } from "@/hooks/useT";
import type { ActivityAnalysis } from "@/lib/api/types";

/** Which card shows its detail (and, later, the portion on the chart). */
export type AnalysisCardId = "ef" | "decoupling";

type AnalysisCardsProps = {
  analysis: ActivityAnalysis;
  /** The card whose detail is shown; null: none (the default, nothing hovered). */
  revealed?: AnalysisCardId | null;
  /** Hover, tap and focus handlers of each card (useRevealOnHover); none: static cards. */
  handlersFor?: (id: AnalysisCardId) => RevealHandlers;
};

export function AnalysisCards({ analysis, revealed = null, handlersFor }: AnalysisCardsProps) {
  const t = useT();
  const locale = useLocale();
  const reasons = formatList(
    analysis.reasons.map((reason) => t(`analysis.reason.${reason}`)),
    locale,
  );

  // `ef === null` with analysable = true does not happen; the check also tells TypeScript
  // that ef is a number below.
  if (!analysis.analysable || analysis.ef === null) {
    return <p className="text-[13px] text-secondary">{t("analysis.unavailable", { reason: reasons })}</p>;
  }

  const ef = formatEf(analysis.ef, locale);
  // Shared by both cards: the API gives one list of flags and one level for the run.
  const reliability = (
    <ReliabilityDetail
      flags={analysis.flags.map((flag) => t(`analysis.flag.${flag}`))}
      reliability={
        analysis.reliability === null
          ? null
          : t("analysis.reliability", {
              level: t(`analysis.reliability.${analysis.reliability}`),
              version: analysis.algorithm_version,
            })
      }
    />
  );

  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <AnalysisCard
        label={t("analysis.ef.label")}
        value={ef}
        unit={t("analysis.ef.unit")}
        interpretation={t("analysis.ef.interpretation", { ef })}
        explanation={t("analysis.ef.explanation")}
        reliability={reliability}
        revealed={revealed === "ef"}
        handlers={handlersFor?.("ef")}
      />
      {analysis.decoupling_pct === null ? (
        <AnalysisCard
          label={t("analysis.decoupling.label")}
          unavailable={t("analysis.decoupling.notAvailable", { reason: reasons })}
        />
      ) : (
        <AnalysisCard
          label={t("analysis.decoupling.label")}
          value={formatPercent(analysis.decoupling_pct, locale)}
          interpretation={
            analysis.decoupling_verdict === null
              ? undefined
              : t(`analysis.decoupling.verdict.${analysis.decoupling_verdict}`)
          }
          explanation={t("analysis.decoupling.explanation")}
          reliability={reliability}
          revealed={revealed === "decoupling"}
          handlers={handlersFor?.("decoupling")}
        />
      )}
    </div>
  );
}

type AnalysisCardProps = {
  label: string;
  value?: string;
  unit?: string;
  interpretation?: string;
  explanation?: string;
  reliability?: ReactNode;
  /** Replaces value and interpretation: "Not available: not enough laps". */
  unavailable?: string;
  revealed?: boolean;
  /** Makes the card focusable and reactive; absent on a card with nothing to reveal. */
  handlers?: RevealHandlers;
};

/** One card: label, value and interpretation; explanation and reliability when revealed. */
function AnalysisCard({
  label,
  value,
  unit,
  interpretation,
  explanation,
  reliability,
  unavailable,
  revealed = false,
  handlers,
}: AnalysisCardProps) {
  return (
    // The wrapper carries the handlers (Card is a plain surface). tabIndex 0: reachable with
    // Tab; no outline, the accent border of the revealed card shows the focus.
    <div
      {...handlers}
      tabIndex={handlers === undefined ? undefined : 0}
      className="rounded-xl outline-none"
    >
      <Card className={`h-full p-3.5 transition-colors duration-150 ${revealed ? "border-accent!" : ""}`}>
        <div className="text-xs text-secondary">{label}</div>
        {unavailable === undefined ? (
          <>
            <div className="mt-1 text-[22px] font-medium">
              {value}
              {unit !== undefined && <span className="ml-1 text-[13px] text-secondary">{unit}</span>}
            </div>
            {interpretation !== undefined && <p className="mt-1 text-[13px]">{interpretation}</p>}
          </>
        ) : (
          <p className="mt-1 text-[13px] text-secondary">{unavailable}</p>
        )}
        {revealed && (
          <div className="mt-2.5 border-t-[0.5px] border-line pt-2.5 text-xs text-secondary">
            {explanation !== undefined && <p>{explanation}</p>}
            {reliability}
          </div>
        )}
      </Card>
    </div>
  );
}

type ReliabilityDetailProps = {
  flags: string[];
  reliability: string | null;
};

/** Reliability flags as chips, then "Reliability: medium · algorithm ef-1". */
function ReliabilityDetail({ flags, reliability }: ReliabilityDetailProps) {
  return (
    <>
      {flags.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-1.5">
          {flags.map((flag) => (
            <li key={flag} className="rounded-md bg-accent-soft px-2 py-0.5 text-text">
              {flag}
            </li>
          ))}
        </ul>
      )}
      {reliability !== null && <p className="mt-2">{reliability}</p>}
    </>
  );
}
