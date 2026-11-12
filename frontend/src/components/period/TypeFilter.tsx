"use client"; // reacts to clicks in the menu and writes the filter into the URL: runs in the browser

// Run type filter of the Overview (F10, design.md §6): "All runs ▾" opens the check menu;
// family headers check or uncheck a whole family; "Unlabelled" and "Clear" under the columns.
// Each click goes into the URL (with the period), and the page reloads the filtered data.

import { CheckMenu, CheckRow, MenuLink } from "@/components/ui/CheckMenu";
import { formatCount, formatNameList } from "@/domain/format";
import { inCatalogueOrder, menuGroups, toggleLabel } from "@/domain/label-selection";
import type { Period } from "@/domain/period";
import {
  EMPTY_TYPE_FILTER,
  summarizeTypeFilter,
  toggleFamily,
  type TypeFilter as TypeFilterValue, // the component takes the name TypeFilter
} from "@/domain/type-filter";
import { useOverviewNavigation } from "@/hooks/useOverviewNavigation";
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
};

export function TypeFilter({ current, catalogue, period }: TypeFilterProps) {
  const t = useT();
  const navigate = useOverviewNavigation();
  const text = useTypeFilterText(current, catalogue);

  // A Period is a valid PeriodChoice: a fixed preset only writes its name to the URL.
  const show = (filter: TypeFilterValue) => navigate(period, filter);

  return (
    // relative: the menu opens under the filter, aligned on its right edge (header's right side)
    <div className="relative">
      <CheckMenu
        trigger={t("filter.trigger", { filter: text ?? t("filter.all") })}
        triggerTone="plain"
        label={t("filter.menu")}
        align="right"
        groups={menuGroups(catalogue, current.labels)}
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
