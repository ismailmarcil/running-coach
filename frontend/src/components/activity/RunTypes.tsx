"use client"; // reacts to clicks in the menu and saves them at once: runs in the browser

// Labels of one run on the Activity page (F10, design.md §7): "Type: Race pace, Track · Edit",
// or "+ Add type" when there is none. Each check is saved at once through a Server Action,
// then the page is refreshed so that the analysis follows (e.g. intervals: no EF).

import { useRouter } from "next/navigation";
import { useOptimistic, useState, useTransition } from "react";

import { saveActivityLabels } from "@/actions/labels";
import { CheckMenu, MenuLink } from "@/components/ui/CheckMenu";
import { formatCount, formatNameList } from "@/domain/format";
import { inCatalogueOrder, menuGroups, toggleLabel } from "@/domain/label-selection";
import { runTypesText } from "@/domain/run-types-text";
import { useLocale, useT } from "@/hooks/useT";
import { labelKey } from "@/i18n/translate";
import type { Label } from "@/lib/api/types";

type RunTypesProps = {
  /** Id of the run, as in the URL: handed to the Server Action, checked by the API. */
  activityId: string;
  /** Labels saved for the run, in display order (ActivityDetail.labels). */
  labels: string[];
  /** The label catalogue, in display order: the menu's columns and rows. */
  catalogue: Label[];
};

export function RunTypes({ activityId, labels, catalogue }: RunTypesProps) {
  const t = useT();
  const locale = useLocale();
  const router = useRouter();
  // While a save is under way, the checks show what the user clicked (optimistic), not yet
  // what the server sent; once it is over, `labels` (refreshed by the server) is shown again.
  const [shown, showOptimistic] = useOptimistic(labels);
  const [, startTransition] = useTransition();
  const [failed, setFailed] = useState(false);

  function toggle(code: string) {
    // From `shown`, not `labels`: two quick clicks build on each other.
    const next = inCatalogueOrder(toggleLabel(shown, code), catalogue);
    setFailed(false);
    startTransition(async () => {
      showOptimistic(next);
      const result = await saveActivityLabels(activityId, next);
      if (!result.ok) {
        setFailed(true); // only the HTTP status is known: one message for every failure
      }
      // Success: the analysis depends on the labels. Failure: show what is really saved.
      router.refresh();
    });
  }

  const text = runTypesText(shown);
  const names = formatNameList(
    text.shown.map((code) => t(labelKey(code))),
    locale,
  );

  return (
    // relative: the menu opens under this row, aligned on its left edge
    <div className="relative flex flex-wrap items-center gap-2.5 text-[13px] text-secondary">
      {shown.length > 0 && (
        <>
          <span>{t("runTypes.label")}</span>
          <span className="font-medium text-text">
            {text.more === 0
              ? names
              : t("runTypes.more", { names, count: formatCount(text.more, locale) })}
          </span>
        </>
      )}
      <CheckMenu
        trigger={shown.length > 0 ? t("runTypes.edit") : t("runTypes.add")}
        label={t("runTypes.menu")}
        groups={menuGroups(catalogue, shown)}
        groupTitle={(family) => t(`label.family.${family}`)}
        itemLabel={(code) => t(labelKey(code))}
        onToggleItem={toggle}
        footer={(close) => (
          <>
            <span className="text-xs text-secondary">
              {failed ? t("runTypes.notSaved") : t("runTypes.saved")}
            </span>
            <MenuLink label={t("runTypes.done")} onClick={close} />
          </>
        )}
      />
    </div>
  );
}
