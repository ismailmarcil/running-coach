"use client"; // reacts to clicks in the menu and writes the filter into the URL: runs in the browser

// Run type filter (F10, design.md §6): "All runs ▾" opens the check menu; family headers
// check or uncheck a whole family; "Unlabelled" and "Clear" under the columns. Each click goes
// into the URL (with the period), and the page reloads the filtered data.
// Two placements: the Overview's header (parameters labels, unlabelled), and a card's title
// line on the Progress page (prefixed parameters, e.g. ef_labels, and families that do not
// apply to the card greyed, with a note saying so). The other filters of the page are
// written back unchanged.

import { CheckMenu, CheckRow, MenuLink } from "@/components/ui/CheckMenu";
import { formatCount, formatNameList } from "@/domain/format";
import { inCatalogueOrder, menuGroups, toggleLabel } from "@/domain/label-selection";
import type { Period } from "@/domain/period";
import {
  EMPTY_TYPE_FILTER,
  summarizeTypeFilter,
  type PrefixedFilter,
  toggleFamily,
  type TypeFilter as TypeFilterValue, // the component takes the name TypeFilter
} from "@/domain/type-filter";
import { usePeriodFilterNavigation } from "@/hooks/usePeriodFilterNavigation";
import { useLocale, useT } from "@/hooks/useT";
import { labelKey } from "@/i18n/translate";
import type { Label } from "@/lib/api/types";

type TypeFilterProps = {
  /** Filter read from the URL by the page: the checks of the menu. */
  current: TypeFilterValue;
  /** The label catalogue, in display order: the menu's columns and rows. */
  catalogue: Label[];
  /** Period read from the URL: kept as is when the filter changes. */
  period: Period;
  /**
   * "header" (Overview): a sober text, the menu under it, aligned right.
   * "card": a 12 px label in a card's title line, the menu aligned left under the nearest
   * `relative` ancestor, chosen by the card (its whole title line: room on a phone).
   */
  placement?: "header" | "card";
  /** Prefix of the filter's parameters in the URL: "" (Overview), "ef_" or "hr_" (cards). */
  prefix?: string;
  /** The page's other filters (other cards), kept as they are when this one changes. */
  otherFilters?: readonly PrefixedFilter[];
  /** Families greyed in the menu (not clickable), and the note shown in its footer. */
  disabledFamilies?: string[];
  note?: string;
};

export function TypeFilter({
  current,
  catalogue,
  period,
  placement = "header",
  prefix = "",
  otherFilters = [],
  disabledFamilies = [],
  note,
}: TypeFilterProps) {
  const t = useT();
  const navigate = usePeriodFilterNavigation();
  const text = useTypeFilterText(current, catalogue);
  const inCard = placement === "card";

  // A Period is a valid PeriodChoice: a fixed preset only writes its name to the URL.
  const show = (filter: TypeFilterValue) => navigate(period, [...otherFilters, { prefix, filter }]);

  return (
    // Header: relative here, the menu opens under the filter (header's right side).
    // Card: no relative here, the card's title line places the menu.
    <div className={inCard ? "inline-block" : "relative"}>
      <CheckMenu
        trigger={t("filter.trigger", { filter: text ?? t("filter.all") })}
        triggerTone={inCard ? "label" : "plain"}
        label={t("filter.menu")}
        align={inCard ? "left" : "right"}
        groups={menuGroups(catalogue, current.labels, disabledFamilies)}
        groupTitle={(family) => t(`label.family.${family}`)}
        itemLabel={(code) => t(labelKey(code))}
        onToggleItem={(code) => show({ ...current, labels: toggleLabel(current.labels, code) })}
        onToggleGroup={(family) =>
          show({ ...current, labels: toggleFamily(current.labels, catalogue, family) })
        }
        footer={() => (
          <>
            <div>
              <CheckRow
                label={t("filter.unlabelled")}
                checked={current.unlabelled}
                onClick={() => show({ ...current, unlabelled: !current.unlabelled })}
              />
            </div>
            {note !== undefined && (
              <span className="flex-1 text-right text-xs text-secondary">{note}</span>
            )}
            <MenuLink label={t("filter.clear")} onClick={() => show(EMPTY_TYPE_FILTER)} />
          </>
        )}
      />
    </div>
  );
}

type TypeFilterTextProps = {
  filter: TypeFilterValue;
  catalogue: Label[];
};

/**
 * The filter as a title suffix, for the weekly chart: " · Easy, Long", nothing without a
 * filter. Same text as the menu's link; rendered by the page, inside WeeklyChart.
 */
export function TypeFilterTitleSuffix({ filter, catalogue }: TypeFilterTextProps) {
  const t = useT();
  const text = useTypeFilterText(filter, catalogue);
  return text === null ? null : t("chart.titleFilter", { filter: text });
}

/**
 * The names ("Easy, Long, Unlabelled") up to 3, else "4 types"; null when nothing is checked
 * (the menu link then says "All runs", the chart title says nothing).
 * A custom hook (its name starts with "use"): it calls useT() and useLocale().
 */
function useTypeFilterText(filter: TypeFilterValue, catalogue: Label[]): string | null {
  const t = useT();
  const locale = useLocale();
  const summary = summarizeTypeFilter(inCatalogueOrder(filter.labels, catalogue), filter.unlabelled);
  switch (summary.kind) {
    case "all":
      return null;
    case "names":
      return formatNameList(
        [
          ...summary.labels.map((code) => t(labelKey(code))),
          ...(summary.unlabelled ? [t("filter.unlabelled")] : []),
        ],
        locale,
      );
    case "count":
      return t("filter.count", { count: formatCount(summary.count, locale) });
  }
}
