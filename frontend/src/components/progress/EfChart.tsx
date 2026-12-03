"use client"; // measures its width and reacts to the hovered or tapped run: runs in the browser

// EF over the period (Progress page, science.md §9): one filled point per eligible run at
// its real date, the 4-week average as a neutral line cut where it does not exist, and the
// overall trend as a light dashed line, shown only when the parent says so (hover or tap on
// the %). Drawn in real pixels, like the laps chart, so that it stays readable on a phone.
// Every value is the API's, only placed and formatted. Tooltip on a run; a click (or a second
// tap on the same run) opens it.

import { useRouter } from "next/navigation";

import { activityTitle } from "@/components/activity/activity-title";
import { DotSeries, type ActivatePointer } from "@/components/charts/DotSeries";
import { LineSeries, type Point } from "@/components/charts/LineSeries";
import { Tooltip } from "@/components/ui/Tooltip";
import {
  dateTicks,
  FINE_STEPS,
  niceRange,
  scaleXByDate,
  scaleYBetween,
  splitAtNulls,
} from "@/domain/chart-scale";
import {
  formatDate,
  formatEf,
  formatHeartRate,
  formatPace,
  formatPercent,
  formatPortionSize,
  formatShortDate,
} from "@/domain/format";
import type { Period } from "@/domain/period";
import { activityHref } from "@/domain/query-string";
import { useChartHover } from "@/hooks/useChartHover";
import { useElementWidth } from "@/hooks/useElementWidth";
import { useLocale, useT } from "@/hooks/useT";
import type { EfPoint, TrendLine } from "@/lib/api/types";

/** Geometry in px: chart height, top and bottom of the plot, left axis, right margin. */
const HEIGHT = 228;
const TOP = 12;
const BOTTOM = 200;
const LEFT = 44;
const RIGHT_MARGIN = 12;
/** Room for one date under the x axis ("Sep 21"): gives how many dates fit. */
const DATE_LABEL_WIDTH = 64;
/** Radius of a 4-week average value alone between two gaps (a line of one point is invisible). */
const LONE_AVERAGE_RADIUS = 1.75;

type EfChartProps = {
  /** Eligible runs of the period, oldest first (API order). Never empty: see EfCard. */
  points: EfPoint[];
  trendLine: TrendLine | null;
  /** The x axis runs over the whole period, not from the first to the last run. */
  period: Period;
  /** Overall trend shown (the % is hovered or tapped). */
  showTrend: boolean;
  /** Query of the run links (period, filter and back=progress). */
  runLinkQuery: string;
};

export function EfChart({ points, trendLine, period, showTrend, runLinkQuery }: EfChartProps) {
  const t = useT();
  const locale = useLocale();
  const router = useRouter();
  const { ref, width } = useElementWidth<HTMLDivElement>();
  const hover = useChartHover();

  // A click opens the run. A tap first shows the tooltip; a second tap on the same run opens it.
  function activate(index: number, pointer: ActivatePointer) {
    if (pointer === "touch" && hover.hovered !== index) {
      hover.show(index);
      return;
    }
    router.push(activityHref(points[index].activity_id, runLinkQuery));
  }

  return (
    // relative: the tooltip is placed in % of this box. Fixed height: the box keeps its place
    // before the first measure (on the server, nothing is drawn yet).
    <div ref={ref} className="relative" style={{ height: HEIGHT }}>
      {width !== null && (
        <Plot
          width={width}
          points={points}
          trendLine={trendLine}
          period={period}
          showTrend={showTrend}
          hovered={hover.hovered}
          onPointEnter={hover.show}
          onPointLeave={hover.hide}
          onPointActivate={activate}
          pointLabel={(index) =>
            `${formatDate(points[index].local_date, locale)} · ${t("progress.ef.tooltip.ef")} ${formatEf(points[index].ef, locale)}`
          }
        />
      )}
    </div>
  );
}

type PlotProps = Omit<EfChartProps, "runLinkQuery"> & {
  /** Measured width of the chart, in px. */
  width: number;
  hovered: number | null;
  onPointEnter: (index: number) => void;
  onPointLeave: () => void;
  onPointActivate: (index: number, pointer: ActivatePointer) => void;
  pointLabel: (index: number) => string;
};

/** The SVG at its measured width, and the tooltip of the hovered run. */
function Plot({
  width,
  points,
  trendLine,
  period,
  showTrend,
  hovered,
  onPointEnter,
  onPointLeave,
  onPointActivate,
  pointLabel,
}: PlotProps) {
  const t = useT();
  const locale = useLocale();
  const right = width - RIGHT_MARGIN;
  const x = (date: string) => scaleXByDate(date, period.from, period.to, LEFT, right);

  // Y axis: round fine steps around every value drawn (points, average, trend ends), not from 0.
  const averages = points.flatMap((point) => (point.trend_ef === null ? [] : [point.trend_ef]));
  const trendEnds = trendLine === null ? [] : [trendLine.start_ef, trendLine.end_ef];
  const values = [...points.map((point) => point.ef), ...averages, ...trendEnds];
  const axis = niceRange(Math.min(...values), Math.max(...values), FINE_STEPS);
  const y = (ef: number) => scaleYBetween(ef, axis.min, axis.max, TOP, BOTTOM);

  const dots: Point[] = points.map((point) => ({ x: x(point.local_date), y: y(point.ef) }));
  // One line per run of known averages: no line across a gap (trend_ef null).
  const averageRuns = splitAtNulls(
    points.map((point) =>
      point.trend_ef === null ? null : { x: x(point.local_date), y: y(point.trend_ef) },
    ),
  );
  const trend: Point[] =
    trendLine === null
      ? []
      : [
          { x: x(trendLine.start_date), y: y(trendLine.start_ef) },
          { x: x(trendLine.end_date), y: y(trendLine.end_ef) },
        ];
  const maxDates = Math.max(2, Math.floor((right - LEFT) / DATE_LABEL_WIDTH));
  const hoveredPoint = hovered === null ? undefined : points[hovered];

  return (
    <>
      <svg
        width={width}
        height={HEIGHT}
        role="group"
        aria-label={t("progress.ef.chart")}
        className="block"
      >
        {axis.ticks.map((value, index) => (
          // Graduations are decimals: the index is the key (0.1 + 0.2 is not exactly 0.3).
          <g key={index}>
            <line
              x1={LEFT}
              x2={right}
              y1={y(value)}
              y2={y(value)}
              strokeWidth={0.5}
              className="stroke-line"
            />
            <text
              x={LEFT - 8}
              y={y(value) + 4}
              textAnchor="end"
              className="fill-muted text-[11px]"
            >
              {formatEf(value, locale)}
            </text>
          </g>
        ))}
        {dateTicks(period.from, period.to, maxDates).map((date) => (
          <text
            key={date}
            x={x(date)}
            y={BOTTOM + 20}
            textAnchor="middle"
            className="fill-muted text-[11px]"
          >
            {formatShortDate(date, locale)}
          </text>
        ))}
        {averageRuns.map((run, index) =>
          run.length === 1 ? (
            <circle
              key={index}
              cx={run[0].x}
              cy={run[0].y}
              r={LONE_AVERAGE_RADIUS}
              className="fill-secondary"
            />
          ) : (
            <LineSeries key={index} points={run} lineStyle="secondary" />
          ),
        )}
        {trend.length > 0 && (
          // Always drawn, made visible on demand: the fade has something to animate.
          <g className={`transition-opacity duration-150 ${showTrend ? "opacity-100" : "opacity-0"}`}>
            <LineSeries points={trend} lineStyle="muted" />
          </g>
        )}
        <DotSeries
          points={dots}
          emphasized={hovered}
          pointLabel={pointLabel}
          onPointEnter={onPointEnter}
          onPointLeave={onPointLeave}
          onPointActivate={onPointActivate}
        />
      </svg>
      {hovered !== null && hoveredPoint !== undefined && (
        <Tooltip x={(dots[hovered].x / width) * 100} y={(dots[hovered].y / HEIGHT) * 100}>
          <RunTooltip point={hoveredPoint} />
        </Tooltip>
      )}
    </>
  );
}

/** What the tooltip says about one run (spec: Progress page, "Infobulle"). */
function RunTooltip({ point }: { point: EfPoint }) {
  const t = useT();
  const locale = useLocale();
  const rows: [string, string][] = [
    [t("progress.ef.tooltip.ef"), formatEf(point.ef, locale)],
    [t("progress.ef.tooltip.decoupling"), formatPercent(point.decoupling_pct, locale)],
    // Pace and HR below are those of this part, not of the whole run.
    [
      t("progress.ef.tooltip.analysedPart"),
      formatPortionSize(point.portion_distance_m, point.portion_duration_s, locale),
    ],
    [t("activity.pace"), formatPace(point.avg_pace_s_per_km, locale)],
    [t("activity.avgHr"), formatHeartRate(point.avg_hr, locale)],
    [t("progress.ef.tooltip.reliability"), t(`progress.ef.reliability.${point.reliability}`)],
  ];
  return (
    <div className="min-w-[170px]">
      <div className="font-medium">{formatDate(point.local_date, locale)}</div>
      <div className="mb-1.5 text-secondary">{activityTitle(point.name, point.local_date, t, locale)}</div>
      <dl className="grid grid-cols-[1fr_auto] gap-x-3.5 text-secondary">
        {rows.map(([label, value]) => (
          <Row key={label} label={label} value={value} />
        ))}
        {/* The 4-week average at this date, set apart: it is not a value of this run. */}
        <Row
          label={t("progress.ef.legend.average")}
          value={formatEf(point.trend_ef, locale)}
          separated
        />
      </dl>
    </div>
  );
}

type RowProps = {
  label: string;
  value: string;
  /** A thin line above, to set the row apart. */
  separated?: boolean;
};

/** One "label … value" line of the tooltip. */
function Row({ label, value, separated = false }: RowProps) {
  const apart = separated ? "mt-1 border-t-[0.5px] border-line pt-1" : "";
  return (
    <>
      <dt className={apart}>{label}</dt>
      <dd className={`text-right font-medium text-text tabular-nums ${apart}`}>{value}</dd>
    </>
  );
}
