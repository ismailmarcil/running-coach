"use client"; // measures its width in the browser to decide whether the plot scrolls

// Laps chart (design.md §7): one pace bar per lap on an inverted axis (higher = faster),
// avg HR (solid line) and max HR (light, dashed) on a right axis. Drawn in real pixels:
// the plot scrolls horizontally when the laps need more than the available width, while
// both axes stay in place. Values are the API's, only formatted and placed.

import { BarSeries } from "@/components/charts/BarSeries";
import { LineSeries, type Point } from "@/components/charts/LineSeries";
import { Card } from "@/components/ui/Card";
import { CLOCK_STEPS, niceRange, niceRangeAbove, scaleYBetween } from "@/domain/chart-scale";
import { formatCount, formatDuration } from "@/domain/format";
import { lapLabelStep, showsLapLabel } from "@/domain/lap-labels";
import { useElementWidth } from "@/hooks/useElementWidth";
import { useLocale, useT } from "@/hooks/useT";
import type { Lap } from "@/lib/api/types";

/** Geometry in px: chart height, top and bottom of the plot, width of the two axes. */
const HEIGHT = 230;
const TOP = 12;
const BOTTOM = 196;
const LEFT_AXIS_WIDTH = 48;
const RIGHT_AXIS_WIDTH = 40;
/** Below this width per lap, the plot scrolls. */
const MIN_LAP_WIDTH = 24;
/** Share of a lap's width taken by its bar, centered. */
const BAR_RATIO = 0.64;

type LapChartProps = {
  laps: Lap[];
};

export function LapChart({ laps }: LapChartProps) {
  const t = useT();
  const locale = useLocale();
  const { ref, width } = useElementWidth<HTMLDivElement>();

  // Before the first measure (server, first render): the minimum width.
  const plotWidth = Math.max(width ?? 0, laps.length * MIN_LAP_WIDTH);
  const lapWidth = plotWidth / laps.length;
  const center = (index: number) => index * lapWidth + lapWidth / 2;

  // Pace: fastest on top, the axis starts below the slowest lap so every bar is visible.
  const paces = laps.flatMap((lap) =>
    lap.avg_pace_s_per_km === null ? [] : [lap.avg_pace_s_per_km],
  );
  const paceAxis = niceRangeAbove(Math.min(...paces), Math.max(...paces), CLOCK_STEPS);
  const paceY = (pace: number) => scaleYBetween(pace, paceAxis.max, paceAxis.min, TOP, BOTTOM);

  // Heart rate: from the lowest average to the highest max.
  const avgHrs = laps.flatMap((lap) => (lap.avg_hr === null ? [] : [lap.avg_hr]));
  const maxHrs = laps.flatMap((lap) => (lap.max_hr === null ? [] : [lap.max_hr]));
  const hasHr = avgHrs.length > 0;
  const hrAxis = niceRange(Math.min(...avgHrs), Math.max(...maxHrs, ...avgHrs));
  const hrY = (bpm: number) => scaleYBetween(bpm, hrAxis.min, hrAxis.max, TOP, BOTTOM);

  const bars = laps.flatMap((lap, index) => {
    if (lap.avg_pace_s_per_km === null) {
      return []; // no distance: no pace, no bar
    }
    const y = paceY(lap.avg_pace_s_per_km);
    const barWidth = lapWidth * BAR_RATIO;
    return [{ x: center(index) - barWidth / 2, y, width: barWidth, height: BOTTOM - y }];
  });
  const hrPoints = (pick: (lap: Lap) => number | null): Point[] =>
    laps.flatMap((lap, index) => {
      const bpm = pick(lap);
      return bpm === null ? [] : [{ x: center(index), y: hrY(bpm) }];
    });
  const labelStep = lapLabelStep(laps.length, plotWidth);

  return (
    <Card className="p-3.5">
      <div className="mb-1 flex flex-wrap items-center justify-between gap-2 text-xs text-secondary">
        <span>{t("laps.title")}</span>
        <span className="flex items-center gap-3">
          <span className="flex items-center gap-1">
            <span className="inline-block size-2.5 rounded-[2px] bg-accent" />
            {t("activity.pace")}
          </span>
          {hasHr && (
            <>
              <span className="flex items-center gap-1">
                <span className="inline-block w-3.5 border-t-[1.5px] border-text" />
                {t("activity.avgHr")}
              </span>
              <span className="flex items-center gap-1">
                <span className="inline-block w-3.5 border-t border-dashed border-muted" />
                {t("activity.maxHr")}
              </span>
            </>
          )}
        </span>
      </div>

      <div className="flex">
        {/* Fixed left axis: pace graduations in m:ss, unit underneath. */}
        <svg width={LEFT_AXIS_WIDTH} height={HEIGHT} className="shrink-0" aria-hidden>
          {paceAxis.ticks.map((pace) => (
            <text
              key={pace}
              x={LEFT_AXIS_WIDTH - 8}
              y={paceY(pace) + 4}
              textAnchor="end"
              className="fill-muted text-[11px]"
            >
              {formatDuration(pace, locale)}
            </text>
          ))}
          <text
            x={LEFT_AXIS_WIDTH - 8}
            y={BOTTOM + 30}
            textAnchor="end"
            className="fill-muted text-[11px]"
          >
            {t("unit.perKm")}
          </text>
        </svg>

        {/* min-w-0: lets this flex item be narrower than the plot, so it scrolls instead. */}
        <div ref={ref} className="min-w-0 flex-1 overflow-x-auto">
          <svg
            width={plotWidth}
            height={HEIGHT}
            role="img"
            aria-label={t("laps.title")}
            className="block"
          >
            {paceAxis.ticks.map((pace) => (
              <line
                key={pace}
                x1={0}
                x2={plotWidth}
                y1={paceY(pace)}
                y2={paceY(pace)}
                strokeWidth={0.5}
                className="stroke-line"
              />
            ))}
            <BarSeries bars={bars} />
            {hasHr && (
              <>
                <LineSeries points={hrPoints((lap) => lap.max_hr)} lineStyle="muted" />
                <LineSeries points={hrPoints((lap) => lap.avg_hr)} lineStyle="text" markers />
              </>
            )}
            {laps.map((lap, index) =>
              showsLapLabel(lap.index, labelStep) ? (
                <text
                  key={lap.index}
                  x={center(index)}
                  y={BOTTOM + 16}
                  textAnchor="middle"
                  className="fill-muted text-[11px]"
                >
                  {formatCount(lap.index, locale)}
                </text>
              ) : null,
            )}
          </svg>
        </div>

        {/* Fixed right axis: heart-rate graduations, unit underneath. */}
        {hasHr && (
          <svg width={RIGHT_AXIS_WIDTH} height={HEIGHT} className="shrink-0" aria-hidden>
            {hrAxis.ticks.map((bpm) => (
              <text key={bpm} x={8} y={hrY(bpm) + 4} className="fill-muted text-[11px]">
                {formatCount(bpm, locale)}
              </text>
            ))}
            <text x={8} y={BOTTOM + 30} className="fill-muted text-[11px]">
              {t("unit.bpm")}
            </text>
          </svg>
        )}
      </div>
    </Card>
  );
}
