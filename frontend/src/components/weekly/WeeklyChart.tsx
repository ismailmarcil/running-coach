"use client"; // reacts to the metric choice and to the hovered point: runs in the browser

// Weekly totals chart (design.md §5): one metric at a time, current week emphasized,
// tooltip with the three totals of the hovered week. Values are the API's, only formatted.

import { useState, type ReactNode } from "react";

import { ChartFrame, PLOT } from "@/components/charts/ChartFrame";
import { LineSeries, type Point } from "@/components/charts/LineSeries";
import { Card } from "@/components/ui/Card";
import { SegmentedControl, type SegmentOption } from "@/components/ui/SegmentedControl";
import { Tooltip } from "@/components/ui/Tooltip";
import { niceScale, scaleX, scaleY } from "@/domain/chart-scale";
import {
  formatAxisValue,
  formatCount,
  formatDistance,
  formatDuration,
  formatMonth,
  formatWeekStart,
} from "@/domain/format";
import { toWeeklySeries, type WeeklyMetric } from "@/domain/weekly-series";
import { useChartHover } from "@/hooks/useChartHover";
import { useLocale, useT } from "@/hooks/useT";
import type { Week } from "@/lib/api/types";

/** Unit of the y axis graduations for each metric (runs: a plain count). */
const AXIS_UNIT: Record<WeeklyMetric, "kilometer" | "hour" | null> = {
  distance: "kilometer",
  time: "hour",
  runs: null,
};

type WeeklyChartProps = {
  /** Weeks of the period, as the API sends them (newest first). */
  weeks: Week[];
  /** Custom period: say under the chart that weekly totals cover whole weeks. */
  showFullWeeksNote?: boolean;
  /** Shown after the title, e.g. the type filter (" · Easy, Long"); nothing when absent. */
  titleSuffix?: ReactNode;
};

export function WeeklyChart({ weeks, showFullWeeksNote = false, titleSuffix }: WeeklyChartProps) {
  const t = useT();
  const locale = useLocale();
  const [metric, setMetric] = useState<WeeklyMetric>("distance");
  const hover = useChartHover();

  const series = toWeeklySeries(weeks, metric);
  const scale = niceScale(Math.max(0, ...series.values), metric === "runs" ? 1 : 0.5);
  const points = series.values.map((value, index) => ({
    x: scaleX(index, series.values.length, PLOT.left, PLOT.right),
    y: scaleY(value, scale.max, PLOT.top, PLOT.bottom),
  }));
  const currentIndex = series.weeks.findIndex((week) => !week.is_complete); // -1: none
  // The hovered index can be out of range for a moment after the period changes.
  const hoveredWeek = hover.hovered === null ? undefined : series.weeks[hover.hovered];

  const options: SegmentOption<WeeklyMetric>[] = [
    { value: "distance", label: t("chart.distance") },
    { value: "time", label: t("chart.time") },
    { value: "runs", label: t("chart.runs") },
  ];

  return (
    <Card className="p-3.5">
      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs text-secondary">
          {t("chart.title")}
          {titleSuffix}
        </span>
        <SegmentedControl options={options} value={metric} onChange={setMetric} label={t("chart.metric")} />
      </div>
      <div className="relative">
        <ChartFrame
          max={scale.max}
          yLabels={scale.ticks.map((value) => ({
            at: value,
            label: formatAxisValue(value, AXIS_UNIT[metric], locale),
          }))}
          pointCount={series.values.length}
          xLabels={series.monthStarts.map((index) => ({
            at: index,
            label: formatMonth(series.weeks[index].week_start, locale),
          }))}
          label={t("chart.title")}
        >
          <LineSeries
            points={points}
            lineStyle="accent"
            markers
            emphasized={currentIndex === -1 ? null : currentIndex}
            onPointEnter={hover.show}
            onPointLeave={hover.hide}
          />
        </ChartFrame>
        {hover.hovered !== null && hoveredWeek !== undefined && (
          <WeekTooltip position={points[hover.hovered]} week={hoveredWeek} />
        )}
      </div>
      {showFullWeeksNote && <p className="mt-1 text-xs text-secondary">{t("chart.fullWeeks")}</p>}
    </Card>
  );
}

type WeekTooltipProps = {
  /** Point of the week in the SVG. */
  position: Point;
  week: Week;
};

/** The three totals of the hovered week, placed over its point. */
function WeekTooltip({ position, week }: WeekTooltipProps) {
  const t = useT();
  const locale = useLocale();
  return (
    <Tooltip x={(position.x / PLOT.width) * 100} y={(position.y / PLOT.height) * 100}>
      <div className="mb-1 font-medium">
        {t("chart.weekOf", { date: formatWeekStart(week.week_start, locale) })}
        {!week.is_complete && <span className="ml-1 text-secondary">{t("chart.currentWeek")}</span>}
      </div>
      <div className="grid grid-cols-[auto_auto] gap-x-3 text-secondary">
        <span>{t("chart.distance")}</span>
        <span className="text-text">{formatDistance(week.distance_m, locale)}</span>
        <span>{t("chart.time")}</span>
        <span className="text-text">{formatDuration(week.duration_s, locale)}</span>
        <span>{t("chart.runs")}</span>
        <span className="text-text">{formatCount(week.run_count, locale)}</span>
      </div>
    </Tooltip>
  );
}
