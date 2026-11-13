// Run labels in a check menu (F10), shared by the Activity page (labels of a run) and the
// Overview filter: columns by family, header state, labels in catalogue order, check / uncheck.
// Pure: no React, no fetch, no project import. The catalogue is the API's, in display order.

/** What these functions need from a catalogue label (the API's Label has more). */
export type CatalogueLabel<F extends string = string> = {
  code: string;
  family: F;
};

/** Mark of a family header: every label checked, some of them, or none (ARIA tri-state). */
export type FamilyCheck = "checked" | "partial" | "unchecked";

/**
 * One column of the menu: a family (`id`), its header mark, and its labels (`id` = code).
 * `disabled`: the family, and all its labels, are greyed and cannot be checked.
 */
export type MenuGroup<F extends string> = {
  id: F;
  mark: FamilyCheck;
  disabled: boolean;
  items: { id: string; checked: boolean; disabled: boolean }[];
};

/**
 * Columns of the menu: one per family, in the order the families first appear in the
 * catalogue (which is sorted by display order), each label under its family.
 * `disabledFamilies`: families that do not apply here, greyed (the EF card uses aerobic runs
 * only: its menu greys the non-aerobic family). A greyed label keeps its check if the URL
 * has it: nothing is unchecked behind the user's back.
 */
export function menuGroups<F extends string>(
  catalogue: readonly CatalogueLabel<F>[],
  selected: readonly string[],
  disabledFamilies: readonly string[] = [],
): MenuGroup<F>[] {
  const families = [...new Set(catalogue.map((label) => label.family))]; // a Set keeps first-seen order
  return families.map((family) => {
    const codes = catalogue.filter((label) => label.family === family).map((label) => label.code);
    const disabled = disabledFamilies.includes(family);
    return {
      id: family,
      mark: familyCheck(codes, selected),
      disabled,
      items: codes.map((code) => ({ id: code, checked: selected.includes(code), disabled })),
    };
  });
}

/** Header mark of a family whose labels are `family`. */
export function familyCheck(family: readonly string[], selected: readonly string[]): FamilyCheck {
  const checked = family.filter((code) => selected.includes(code)).length;
  if (checked === 0) {
    return "unchecked";
  }
  return checked === family.length ? "checked" : "partial";
}

/** The selected codes in catalogue order; a code missing from the catalogue is left out. */
export function inCatalogueOrder(
  selected: readonly string[],
  catalogue: readonly CatalogueLabel[],
): string[] {
  return catalogue.filter((label) => selected.includes(label.code)).map((label) => label.code);
}

/** Check `code` if it is not, uncheck it if it is. Order is not kept: see inCatalogueOrder. */
export function toggleLabel(selected: readonly string[], code: string): string[] {
  return selected.includes(code)
    ? selected.filter((candidate) => candidate !== code)
    : [...selected, code];
}
