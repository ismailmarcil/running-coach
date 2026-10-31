"use client"; // reacts to clicks and keeps the dates being typed: runs in the browser

import { useState } from "react";

import { SegmentedControl, type SegmentOption } from "@/components/ui/SegmentedControl";
import { FIXED_PRESETS, type Period, type Preset } from "@/domain/period";
import { usePeriodNavigation } from "@/hooks/usePeriodNavigation";

// TODO(i18n): English text written here until useT exists (F11 sub-step 6).
const OPTIONS: SegmentOption<Preset>[] = [
  ...FIXED_PRESETS.map((preset) => ({ value: preset, label: preset })),
  { value: "custom", label: "Custom" },
];

type PeriodSelectorProps = {
  /** Period read from the URL by the page: gives the active button and the initial dates. */
  current: Period;
};

/** Presets 4W / 12W / 6M / 1Y, or Custom with two dates. Every choice goes into the URL. */
export function PeriodSelector({ current }: PeriodSelectorProps) {
  const goTo = usePeriodNavigation();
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
    goTo({ preset });
  }

  function changeDates(nextFrom: string, nextTo: string) {
    setFrom(nextFrom);
    setTo(nextTo);
    // An empty field gives ""; "YYYY-MM-DD" strings compare like dates.
    if (nextFrom !== "" && nextTo !== "" && nextFrom <= nextTo) {
      goTo({ preset: "custom", from: nextFrom, to: nextTo });
    }
  }

  const dateField = "h-[30px] rounded-lg border-[0.5px] border-line bg-transparent px-2 scheme-light-dark";

  return (
    <div className="flex flex-wrap items-center gap-2 text-[13px]">
      <SegmentedControl
        options={OPTIONS}
        value={showDates ? "custom" : current.preset}
        onChange={selectPreset}
        label="Period"
      />
      {showDates && (
        <>
          <label className="flex items-center gap-1 text-secondary">
            From
            <input
              type="date"
              value={from}
              max={to}
              onChange={(event) => changeDates(event.target.value, to)}
              className={dateField}
            />
          </label>
          <label className="flex items-center gap-1 text-secondary">
            To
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
