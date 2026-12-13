"use client"; // measures its width and reacts to the hovered or tapped column: runs in the browser

// Pace by heart-rate band over the period (Progress page, design.md §8, science.md §14): one
// column per band listed by the API, by increasing heart rate. For a band with enough runs, a
// thin line from the fast quartile (top) to the slow one (bottom) and a dot on the mean pace;
// for the others, a short note instead. Under each column: the band in %, in bpm, the mean pace
// and the number of runs. Drawn in real pixels, like the EF chart. Every value is the API's,
// only placed and formatted. Tooltip on a column (hover, tap or keyboard focus); no click.

import { useRef, type PointerEvent } from "react";

import { RangeSeries, type RangeItem } from "@/components/charts/RangeSeries";
import { Tooltip } from "@/components/ui/Tooltip";
import { TooltipRow } from "@/components/ui/TooltipRow";
import { paddedRange, scaleYBetween } from "@/domain/chart-scale";
import { formatCount, formatMinutes, formatPace, formatPaceClock, MISSING } from "@/domain/format";
import { bandBounds } from "@/domain/hr-band";
import { useChartHover } from "@/hooks/useChartHover";
import { useElementWidth } from "@/hooks/useElementWidth";
import { useLocale, useT } from "@/hooks/useT";
import type { MessageKey, TranslateFn } from "@/i18n/translate";
import type { SpeedByHrBandProfile } from "@/lib/api/types";

/** Geometry in px (mockup progress-hr-band.html): height, top and bottom of the plot, margins. */
const HEIGHT = 275;
const TOP = 12;
const BOTTOM = 190;
const LEFT = 44;
const RIGHT_MARGIN = 12;
/** Width of a column; narrower only when the card has less room (phone). */
const COLUMN_WIDTH = 90;
/** Baselines of the texts under the plot: band, bpm, mean pace, number of runs. */
const BAND_Y = 208;
const BPM_Y = 222;
const MEAN_Y = 246;
const RUNS_Y = 264;
/** Height of a column's hover area, from the top: the plot and the texts under it. */
const HIT_HEIGHT = 270;
/** Middle of the plot: the note of a band without marks, and its tooltip. */
const MIDDLE_Y = (TOP + BOTTOM) / 2;
/** Gap between the two lines of the "Not enough / runs (6 needed)" note. */
const NOTE_LINE_GAP = 14;
/** Pace axis: graduations every 30 s, at least 10 s beyond the drawn quartiles. */
const PACE_STEP_S = 30;
const PACE_MARGIN_S = 10;

/** Width of the chart when every column has its full width: what the card wraps around. */
function chartWidth(bandCount: number): number {
  return LEFT + COLUMN_WIDTH * bandCount + RIGHT_MARGIN;
}

type HrBandChartProps = {
  /** Bands of the period, by increasing heart rate (API order). Never empty: see HrBandCard. */
  bands: SpeedByHrBandProfile[];
  /** Runs a band needs for its paces (from the API): the note of the other bands. */
  minRunsPerBand: number;
};

export function HrBandChart({ bands, minRunsPerBand }: HrBandChartProps) {
  const { ref, width } = useElementWidth<HTMLDivElement>();
  const hover = useChartHover();

  return (
    // relative: the tooltip is placed in % of this box. Its width is that of the full columns,
    // at most the card's: on a phone the columns get narrower. Fixed height: the box keeps
    // its place before the first measure (on the server, nothing is drawn yet).
    <div
      ref={ref}
      className="relative max-w-full"
      style={{ width: chartWidth(bands.length), height: HEIGHT }}
    >
      {width !== null && (
        <Plot
          width={width}
          bands={bands}
          minRunsPerBand={minRunsPerBand}
          hovered={hover.hovered}
          onShow={hover.show}
          onHide={hover.hide}
        />
      )}
    </div>
  );
}

type PlotProps = HrBandChartProps & {
  /** Measured width of the chart, in px. */
  width: number;
  hovered: number | null;
  onShow: (index: number) => void;
  onHide: () => void;
};

/** The SVG at its measured width, and the tooltip of the hovered column. */
function Plot({ width, bands, minRunsPerBand, hovered, onShow, onHide }: PlotProps) {
  const t = useT();
  const locale = useLocale();
  const columnWidth = Math.min(COLUMN_WIDTH, (width - LEFT - RIGHT_MARGIN) / bands.length);
  const right = LEFT + columnWidth * bands.length;
  const centerX = (index: number) => LEFT + columnWidth * (index + 0.5);

  // Pace axis on the drawn quartiles only (bands with status ok), the fast paces on top.
  // No band drawn (all short of runs): no axis and no grid, the columns keep their notes.
  const quartiles = bands.flatMap((band) => {
    const fast = band.fast_quartile_pace_s_per_km;
    const slow = band.slow_quartile_pace_s_per_km;
    return band.status === "ok" && fast !== null && slow !== null ? [fast, slow] : [];
  });
  const axis = quartiles.length > 0 ? paddedRange(quartiles, PACE_MARGIN_S, PACE_STEP_S) : null;
  const y = (pace: number) =>
    axis === null ? MIDDLE_Y : scaleYBetween(pace, axis.max, axis.min, TOP, BOTTOM);

  const marks = bands.map((band) => drawnMark(band));
  const items: RangeItem[] = marks.flatMap((mark, index) =>
    mark === null
      ? []
      : [{ x: centerX(index), yLow: y(mark.slow), yHigh: y(mark.fast), yMean: y(mark.mean) }],
  );
  const hoveredBand = hovered === null ? undefined : bands[hovered];
  const hoveredMark = hovered === null ? null : (marks[hovered] ?? null);

  return (
    <>
      <svg
        width={width}
        height={HEIGHT}
        role="group"
        aria-label={t("progress.hrBand.chart")}
        className="block"
      >
        {axis?.ticks.map((pace) => (
          // Graduations are whole multiples of 30 s: the value is a stable key.
          <g key={pace}>
            <line
              x1={LEFT}
              x2={right}
              y1={y(pace)}
              y2={y(pace)}
              strokeWidth={0.5}
              className="stroke-line"
            />
            <text x={LEFT - 8} y={y(pace) + 4} textAnchor="end" className="fill-muted text-[11px]">
              {formatPaceClock(pace, locale)}
            </text>
          </g>
        ))}
        <RangeSeries items={items} />
        {bands.map((band, index) => (
          // Bands come in a fixed order for given data: the index is a stable key.
          <Column
            key={index}
            band={band}
            hasMark={marks[index] !== null}
            x={centerX(index)}
            minRunsPerBand={minRunsPerBand}
          />
        ))}
        {bands.map((band, index) => (
          <HitArea
            key={index}
            x={centerX(index) - columnWidth / 2}
            width={columnWidth}
            label={columnLabel(band, marks[index] !== null, t, locale)}
            onShow={() => onShow(index)}
            onHide={onHide}
          />
        ))}
      </svg>
      {hovered !== null && hoveredBand !== undefined && (
        // Above the top of the mark (the fast quartile), or the middle of a column without one.
        <Tooltip
          x={(centerX(hovered) / width) * 100}
          y={((hoveredMark === null ? MIDDLE_Y : y(hoveredMark.fast)) / HEIGHT) * 100}
        >
          <BandTooltip band={hoveredBand} hasMark={hoveredMark !== null} />
        </Tooltip>
      )}
    </>
  );
}

/** The three paces of a band drawn with a mark, or null (not enough runs: no paces). */
type Mark = { fast: number; slow: number; mean: number };

function drawnMark(band: SpeedByHrBandProfile): Mark | null {
  const fast = band.fast_quartile_pace_s_per_km;
  const slow = band.slow_quartile_pace_s_per_km;
  const mean = band.mean_pace_s_per_km;
  if (band.status !== "ok" || fast === null || slow === null || mean === null) {
    return null;
  }
  return { fast, slow, mean };
}

type ColumnProps = {
  band: SpeedByHrBandProfile;
  hasMark: boolean;
  /** Center of the column, in px. */
  x: number;
  minRunsPerBand: number;
};

/** The texts of one column: its note when it has no mark, then the four lines under the plot. */
function Column({ band, hasMark, x, minRunsPerBand }: ColumnProps) {
  const t = useT();
  const locale = useLocale();
  return (
    <g textAnchor="middle">
      {!hasMark &&
        (band.runs_count === 0 ? (
          <text x={x} y={MIDDLE_Y} className="fill-muted text-[11px]">
            {t("progress.hrBand.noData")}
          </text>
        ) : (
          <>
            <text x={x} y={MIDDLE_Y} className="fill-muted text-[11px]">
              {t("progress.hrBand.notEnough.first")}
            </text>
            <text x={x} y={MIDDLE_Y + NOTE_LINE_GAP} className="fill-muted text-[11px]">
              {t("progress.hrBand.notEnough.second", { min: formatCount(minRunsPerBand, locale) })}
            </text>
          </>
        ))}
      <text x={x} y={BAND_Y} className="fill-secondary text-xs">
        {percentText(band, t, locale)}
      </text>
      <text x={x} y={BPM_Y} className="fill-muted text-[11px]">
        {bpmText(band, t, locale)}
      </text>
      {hasMark && band.mean_pace_s_per_km !== null ? (
        <text x={x} y={MEAN_Y} className="fill-text text-[15px] font-medium">
          {formatPaceClock(band.mean_pace_s_per_km, locale)}
        </text>
      ) : (
        <text x={x} y={MEAN_Y} className="fill-muted text-[15px]">
          {MISSING}
        </text>
      )}
      <text x={x} y={RUNS_Y} className="fill-secondary text-xs">
        {runsText(band.runs_count, t, locale)}
      </text>
    </g>
  );
}

type HitAreaProps = {
  /** Left edge and width of the column, in px. */
  x: number;
  width: number;
  /** Accessible name: what the column says, read by screen readers. */
  label: string;
  onShow: () => void;
  onHide: () => void;
};

/**
 * Transparent area over a whole column, that shows its tooltip. A mouse shows it on hover
 * and hides it on leave; a finger shows it with a tap, and a tap elsewhere hides it (the area
 * loses the focus); the keyboard shows it on focus (Tab) and hides it on blur. No click
 * action: nothing opens. Same pointer distinction as DotSeries.
 */
function HitArea({ x, width, label, onShow, onHide }: HitAreaProps) {
  // Was the last pointer pressed here a mouse? A ref, not a state: nothing to redraw.
  const lastPointer = useRef<"mouse" | "touch">("mouse");
  const mouseOnly = (action: () => void) => (event: PointerEvent) => {
    if (event.pointerType === "mouse") action();
  };
  return (
    <rect
      x={x}
      y={0}
      width={width}
      height={HIT_HEIGHT}
      fill="transparent"
      role="img"
      tabIndex={0}
      aria-label={label}
      className="outline-none"
      onPointerEnter={mouseOnly(onShow)}
      onPointerLeave={mouseOnly(onHide)}
      onPointerDown={(event) => {
        lastPointer.current = event.pointerType === "mouse" ? "mouse" : "touch";
      }}
      onClick={() => {
        if (lastPointer.current === "touch") onShow();
      }}
      // A tap also gives the focus: only a keyboard focus (:focus-visible) shows the tooltip
      // here, the tap's own click does it for a finger.
      onFocus={(event) => {
        if (event.currentTarget.matches(":focus-visible")) onShow();
      }}
      onBlur={onHide}
    />
  );
}

type BandTooltipProps = {
  band: SpeedByHrBandProfile;
  hasMark: boolean;
};

/** What the tooltip says about one band (design.md §8, "Infobulle"). */
function BandTooltip({ band, hasMark }: BandTooltipProps) {
  const t = useT();
  const locale = useLocale();
  const fast = band.fast_quartile_pace_s_per_km;
  const slow = band.slow_quartile_pace_s_per_km;
  const paces: [string, string][] =
    hasMark && fast !== null && slow !== null
      ? [
          [t("progress.hrBand.tooltip.meanPace"), formatPace(band.mean_pace_s_per_km, locale)],
          [
            t("progress.hrBand.tooltip.typicalRange"),
            // From the fast quartile to the slow one: "7:02 – 7:30 /km".
            t("progress.hrBand.tooltip.rangeValue", {
              fast: formatPaceClock(fast, locale),
              slow: formatPace(slow, locale),
            }),
          ],
        ]
      : [];
  const rows: [string, string][] = [
    ...paces,
    [t("progress.hrBand.tooltip.runs"), formatCount(band.runs_count, locale)],
    [t("progress.hrBand.tooltip.time"), formatMinutes(band.duration_s, locale)],
  ];
  return (
    <div>
      <div className="font-medium">
        {t("progress.hrBand.tooltip.title", {
          band: percentText(band, t, locale),
          bpm: bpmText(band, t, locale),
        })}
      </div>
      <dl className="mt-1 grid grid-cols-[1fr_auto] gap-x-3.5 gap-y-0.5 text-secondary">
        {rows.map(([label, value]) => (
          <TooltipRow key={label} label={label} value={value} />
        ))}
      </dl>
    </div>
  );
}

/** Message keys of the three shapes of a band's bounds (domain/hr-band.ts), in % and in bpm. */
const PERCENT_KEYS = {
  range: "progress.hrBand.band.range",
  below: "progress.hrBand.band.below",
  above: "progress.hrBand.band.above",
} as const satisfies Record<string, MessageKey>;
const BPM_KEYS = {
  range: "progress.hrBand.band.bpmRange",
  below: "progress.hrBand.band.bpmBelow",
  above: "progress.hrBand.band.bpmAbove",
} as const satisfies Record<string, MessageKey>;

/** "75–80 %", "< 50 %", "≥ 100 %". */
function percentText(band: SpeedByHrBandProfile, t: TranslateFn, locale: string): string {
  return boundsText(band.band_start_pct, band.band_end_pct, PERCENT_KEYS, t, locale);
}

/** "155–165 bpm", "< 103 bpm", "≥ 206 bpm". */
function bpmText(band: SpeedByHrBandProfile, t: TranslateFn, locale: string): string {
  return boundsText(band.band_start_bpm, band.band_end_bpm, BPM_KEYS, t, locale);
}

function boundsText(
  start: number | null,
  end: number | null,
  keys: typeof PERCENT_KEYS | typeof BPM_KEYS,
  t: TranslateFn,
  locale: string,
): string {
  const bounds = bandBounds(start, end);
  if (bounds === null) {
    return ""; // no bound at all: never listed by the API (see bandBounds)
  }
  switch (bounds.kind) {
    case "range":
      return t(keys.range, { from: formatCount(bounds.from, locale), to: formatCount(bounds.to, locale) });
    case "below":
      return t(keys.below, { to: formatCount(bounds.to, locale) });
    case "above":
      return t(keys.above, { from: formatCount(bounds.from, locale) });
  }
}

/** "1 run", "11 runs". */
function runsText(count: number, t: TranslateFn, locale: string): string {
  const key = count === 1 ? "progress.hrBand.runs.one" : "progress.hrBand.runs.other";
  return t(key, { count: formatCount(count, locale) });
}

/** "75–80 %, 155–165 bpm, mean pace 7:14 /km, 11 runs" (without the pace when not drawn). */
function columnLabel(
  band: SpeedByHrBandProfile,
  hasMark: boolean,
  t: TranslateFn,
  locale: string,
): string {
  const parts = {
    band: percentText(band, t, locale),
    bpm: bpmText(band, t, locale),
    runs: runsText(band.runs_count, t, locale),
  };
  return hasMark
    ? t("progress.hrBand.aria.band", { ...parts, pace: formatPace(band.mean_pace_s_per_km, locale) })
    : t("progress.hrBand.aria.bandWithoutPace", parts);
}
