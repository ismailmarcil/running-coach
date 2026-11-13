"use client"; // reacts to clicks and keeps the dates being typed: runs in the browser

import { useState } from "react";

import { SegmentedControl, type SegmentOption } from "@/components/ui/SegmentedControl";
import { FIXED_PRESETS, type Period, type Preset } from "@/domain/period";
import type { TypeFilter } from "@/domain/type-filter";
import { usePeriodFilterNavigation } from "@/hooks/usePeriodFilterNavigation";
import { useT } from "@/hooks/useT";

type PeriodSelectorProps = {
  /** Period read from the URL by the page: gives the active button and the initial dates. */
  current: Period;
  /** Type filter read from the URL: kept as is when the period changes. */
  filter: TypeFilter;
  /** Prefix of the filter's parameters: "" on the Overview, "ef_" on the Progress page. */
  filterPrefix?: string;
};

/** Presets 4W / 12W / 6M / 1Y, or Custom with two dates. Every choice goes into the URL. */
export function PeriodSelector({ current, filter, filterPrefix = "" }: PeriodSelectorProps) {
  const t = useT();
  const navigate = usePeriodFilterNavigation(filterPrefix);
  // State kept in the browser between two renders: are the date fields shown, and their values.
  const [showDates, setShowDates] = useState(current.preset === "custom");
  const [from, setFrom] = useState(current.from);
  const [to, setTo] = useState(current.to);

  function selectPreset(preset: Preset) {
    if (preset === "custom") {
      setShowDates(true); // nothing to load until two dates are chosen
      return;
    }
    setShowDates(false);
    navigate({ preset }, filter);
  }

  function changeDates(nextFrom: string, nextTo: string) {
    setFrom(nextFrom);
    setTo(nextTo);
    // An empty field gives ""; "YYYY-MM-DD" strings compare like dates.
    if (nextFrom !== "" && nextTo !== "" && nextFrom <= nextTo) {
      navigate({ preset: "custom", from: nextFrom, to: nextTo }, filter);
    }
  }

  const options: SegmentOption<Preset>[] = [
    ...FIXED_PRESETS.map((preset) => ({ value: preset, label: t(`period.preset.${preset}`) })),
    { value: "custom", label: t("period.custom") },
  ];
  const dateField = "h-[30px] rounded-lg border-[0.5px] border-line bg-transparent px-2 scheme-light-dark";

  return (
    <div className="flex flex-wrap items-center gap-2 text-[13px]">
      <SegmentedControl
        options={options}
        value={showDates ? "custom" : current.preset}
        onChange={selectPreset}
        label={t("period.label")}
      />
      {showDates && (
        <>
          <label className="flex items-center gap-1 text-secondary">
            {t("period.from")}
            <input
              type="date"
              value={from}
              max={to}
              onChange={(event) => changeDates(event.target.value, to)}
              className={dateField}
            />
          </label>
          <label className="flex items-center gap-1 text-secondary">
            {t("period.to")}
            <input
              type="date"
              value={to}
              min={from}
              onChange={(event) => changeDates(from, event.target.value)}
              className={dateField}
            />
          </label>
        </>
      )}
    </div>
  );
}
