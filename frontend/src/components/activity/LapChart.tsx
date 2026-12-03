"use client"; // measures its width and reacts to the hovered lap: runs in the browser

// Laps chart (design.md §7): one pace bar per lap on an inverted axis (higher = faster),
// avg HR (solid line) and max HR (light, dashed) on a right axis. Drawn in real pixels:
// the plot scrolls horizontally when the laps need more than the available width, while
// both axes stay in place. Tooltip on the hovered lap. Values are the API's, only formatted
// and placed. Optional highlight of the analysed portion (design.md §7.1): band behind its
// laps (from inside the first one when the warm-up cut falls in it), other laps dimmed,
// dashed "½" line at its middle in time, sentence under the chart.

import { useState } from "react";

import { BarSeries } from "@/components/charts/BarSeries";
import { LineSeries, type Point } from "@/components/charts/LineSeries";
import { RangeBand, RangeMarker } from "@/components/charts/RangeHighlight";
import { Card } from "@/components/ui/Card";
import { Tooltip } from "@/components/ui/Tooltip";
import { alignedRange, CLOCK_STEPS, niceRangeAbove, scaleYBetween } from "@/domain/chart-scale";
import {
  formatCount,
  formatDistance,
  formatDuration,
  formatHeartRate,
  formatPace,
  formatPortionSize,
} from "@/domain/format";
import { lapLabelStep, showsLapLabel } from "@/domain/lap-labels";
import { portionGeometry } from "@/domain/portion-geometry";
import { useChartHover } from "@/hooks/useChartHover";
import { useElementWidth } from "@/hooks/useElementWidth";
import { useLocale, useT } from "@/hooks/useT";
import type { AnalysisPortion, Lap } from "@/lib/api/types";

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

/** The analysed portion to show on the chart (F9). */
export type LapHighlight = {
  portion: AnalysisPortion;
  /** false when the HR max is unknown: the sentence says the aerobic ceiling was not checked. */
  aerobicCeilingChecked: boolean;
  /** false when the decoupling was not computed (not_enough_laps): no "½" line, no halves. */
  showMiddle: boolean;
  /** false: nothing changes on the chart (the highlight is drawn, but transparent). */
  visible: boolean;
};

type LapChartProps = {
  laps: Lap[];
  highlight?: LapHighlight;
};

export function LapChart({ laps, highlight }: LapChartProps) {
  const t = useT();
  const locale = useLocale();
  const { ref, width } = useElementWidth<HTMLDivElement>();
  const hover = useChartHover();
  // How far the plot is scrolled: the tooltip lives outside the scrolling area (which would
  // clip it), so its position is shifted by this amount.
  const [scrollLeft, setScrollLeft] = useState(0);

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

  // Heart rate: from below the lowest average to the highest max, one label on each pace
  // grid line (whole bpm only).
  const avgHrs = laps.flatMap((lap) => (lap.avg_hr === null ? [] : [lap.avg_hr]));
  const maxHrs = laps.flatMap((lap) => (lap.max_hr === null ? [] : [lap.max_hr]));
  const hasHr = avgHrs.length > 0;
  const hrAxis = alignedRange(
    Math.min(...avgHrs),
    Math.max(...maxHrs, ...avgHrs),
    paceAxis.ticks.length,
    1,
  );
  const hrY = (bpm: number) => scaleYBetween(bpm, hrAxis.min, hrAxis.max, TOP, BOTTOM);

  // Portion in lap slots (null: no highlight, or a lap of the portion is not drawn).
  const geometry = highlight === undefined ? null : portionGeometry(highlight.portion, laps);
  const visible = highlight?.visible === true && geometry !== null;
  const outside = (index: number) =>
    geometry !== null && (index < geometry.firstSlot || index > geometry.lastSlot);

  const bars = laps.flatMap((lap, index) => {
    if (lap.avg_pace_s_per_km === null) {
      return []; // no distance: no pace, no bar
    }
    const y = paceY(lap.avg_pace_s_per_km);
    const barWidth = lapWidth * BAR_RATIO;
    return [
      {
        x: center(index) - barWidth / 2,
        y,
        width: barWidth,
        height: BOTTOM - y,
        dimmed: visible && outside(index),
      },
    ];
  });
  const hrPoints = (pick: (lap: Lap) => number | null): Point[] =>
    laps.flatMap((lap, index) => {
      const bpm = pick(lap);
      return bpm === null ? [] : [{ x: center(index), y: hrY(bpm) }];
    });
  const labelStep = lapLabelStep(laps.length, plotWidth);

  // Tooltip above the plot, centered on the hovered lap, in % of the row (axes included).
  const rowWidth = LEFT_AXIS_WIDTH + (width ?? plotWidth) + (hasHr ? RIGHT_AXIS_WIDTH : 0);
  const hoveredLap = hover.hovered === null ? undefined : laps[hover.hovered];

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
          {geometry !== null && (
            <span
              className={`flex items-center gap-1 transition-opacity duration-150 ${visible ? "opacity-100" : "opacity-0"}`}
            >
              <span className="inline-block h-2.5 w-3 border-[0.5px] border-accent bg-accent/10" />
              {t("analysis.legend")}
            </span>
          )}
        </span>
      </div>

      {/* relative: the tooltip is placed in % of this row */}
      <div className="relative flex">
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
        <div
          ref={ref}
          onScroll={(event) => setScrollLeft(event.currentTarget.scrollLeft)}
          className="min-w-0 flex-1 overflow-x-auto"
        >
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
            {geometry !== null && (
              <RangeBand
                x={geometry.start * lapWidth}
                width={(geometry.lastSlot + 1 - geometry.start) * lapWidth}
                top={TOP - 6}
                bottom={BOTTOM}
                visible={visible}
              />
            )}
            <BarSeries bars={bars} />
            {hasHr && (
              <>
                <LineSeries points={hrPoints((lap) => lap.max_hr)} lineStyle="muted" />
                <LineSeries points={hrPoints((lap) => lap.avg_hr)} lineStyle="text" markers />
              </>
            )}
            {geometry !== null && highlight?.showMiddle === true && (
              <RangeMarker
                x={geometry.middle * lapWidth}
                top={TOP - 2}
                bottom={BOTTOM}
                label={t("analysis.middleMark")}
                visible={visible}
              />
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
            {/* Invisible column per lap, drawn last (on top): the whole lap is hoverable. */}
            {laps.map((lap, index) => (
              <rect
                key={lap.index}
                x={index * lapWidth}
                y={TOP}
                width={lapWidth}
                height={BOTTOM - TOP}
                fill="transparent"
                onPointerEnter={() => hover.show(index)}
                onPointerLeave={hover.hide}
              />
            ))}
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

        {hover.hovered !== null && hoveredLap !== undefined && (
          <Tooltip
            x={((LEFT_AXIS_WIDTH + center(hover.hovered) - scrollLeft) / rowWidth) * 100}
            y={(TOP / HEIGHT) * 100}
          >
            <LapTooltipText lap={hoveredLap} />
          </Tooltip>
        )}
      </div>

      {highlight !== undefined && geometry !== null && (
        <PortionText highlight={highlight} visible={visible} />
      )}
    </Card>
  );
}

type PortionTextProps = {
  highlight: LapHighlight;
  visible: boolean;
};

/**
 * Two light lines under the chart: which laps were analysed, over what distance and time,
 * then what the dashed line means. Always laid out (transparent when hidden), so the card never jumps.
 */
function PortionText({ highlight, visible }: PortionTextProps) {
  const t = useT();
  const locale = useLocale();
  const { portion, aerobicCeilingChecked, showMiddle } = highlight;
  const values = {
    first: formatCount(portion.first_lap, locale),
    last: formatCount(portion.last_lap, locale),
    size: formatPortionSize(portion.distance_m, portion.duration_s, locale),
  };
  return (
    <div
      className={`mt-2 text-xs text-secondary transition-opacity duration-150 ${visible ? "opacity-100" : "opacity-0"}`}
      aria-hidden={!visible}
    >
      <p>
        {aerobicCeilingChecked
          ? t("analysis.portion", values)
          : t("analysis.portion.hrMaxUnknown", values)}
      </p>
      {showMiddle && <p>{t("analysis.portion.middle")}</p>}
    </div>
  );
}

type LapTooltipTextProps = {
  lap: Lap;
};

/**
 * Lap number, then one row per value (label, value of the lap, and for distance and time
 * where the lap starts and ends in the run: running totals from the API). Short rows rather
 * than one long sentence, like the weekly tooltip. No HR row when the lap has none.
 */
function LapTooltipText({ lap }: LapTooltipTextProps) {
  const t = useT();
  const locale = useLocale();
  const span = (start: string, end: string) => t("laps.tooltip.span", { start, end });
  return (
    <>
      <div className="mb-1 font-medium">
        {t("laps.tooltip.lap", { index: formatCount(lap.index, locale) })}
      </div>
      <div className="grid grid-cols-[auto_auto_auto] gap-x-3 text-secondary">
        <span>{t("activity.distance")}</span>
        <span className="text-text">{formatDistance(lap.distance_m, locale)}</span>
        <span>
          {span(
            formatDistance(lap.start_distance_m, locale),
            formatDistance(lap.end_distance_m, locale),
          )}
        </span>
        <span>{t("activity.time")}</span>
        <span className="text-text">{formatDuration(lap.duration_s, locale)}</span>
        <span>
          {span(
            formatDuration(lap.start_duration_s, locale),
            formatDuration(lap.end_duration_s, locale),
          )}
        </span>
        <span>{t("activity.pace")}</span>
        <span className="col-span-2 text-text">{formatPace(lap.avg_pace_s_per_km, locale)}</span>
        {lap.avg_hr !== null && (
          <>
            <span>{t("activity.avgHr")}</span>
            <span className="col-span-2 text-text">{formatHeartRate(lap.avg_hr, locale)}</span>
          </>
        )}
        {lap.max_hr !== null && (
          <>
            <span>{t("activity.maxHr")}</span>
            <span className="col-span-2 text-text">{formatHeartRate(lap.max_hr, locale)}</span>
          </>
        )}
      </div>
    </>
  );
}
