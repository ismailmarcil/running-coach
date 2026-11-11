"use client"; // keeps which card is hovered, tapped or focused: state lives in the browser

// Laps chart and analysis cards of one run (design.md §7.1), linked by one piece of state:
// which card is revealed. While one is, that card shows its detail and the chart shows the
// analysed portion; otherwise the chart stays as it is.

import { AnalysisCards, type AnalysisCardId } from "@/components/activity/AnalysisCards";
import { LapChart, type LapHighlight } from "@/components/activity/LapChart";
import { useRevealOnHover } from "@/hooks/useRevealOnHover";
import type { ActivityAnalysis, Lap } from "@/lib/api/types";

type ActivityAnalysisSectionProps = {
  laps: Lap[];
  analysis: ActivityAnalysis;
};

export function ActivityAnalysisSection({ laps, analysis }: ActivityAnalysisSectionProps) {
  const reveal = useRevealOnHover<AnalysisCardId>();

  // Only an analysable run has a portion to show: a run that is not (too short...) can come
  // with a portion, but no card points at it.
  const highlight: LapHighlight | undefined =
    analysis.analysable && analysis.portion !== null
      ? {
          portion: analysis.portion,
          aerobicCeilingChecked: !analysis.flags.includes("hr_max_unknown"),
          showMiddle: analysis.decoupling_pct !== null,
          visible: reveal.revealed !== null, // whichever card: the same portion
        }
      : undefined;

  return (
    <>
      <LapChart laps={laps} highlight={highlight} />
      <AnalysisCards
        analysis={analysis}
        revealed={reveal.revealed}
        handlersFor={reveal.handlersFor}
      />
    </>
  );
}
