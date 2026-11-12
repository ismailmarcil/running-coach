import { describe, expect, it } from "vitest";

import { familyCheck, inCatalogueOrder, menuGroups, toggleLabel } from "@/domain/label-selection";

// Extract of the API catalogue, in display order.
const CATALOGUE = [
  { code: "easy", family: "aerobic" },
  { code: "long", family: "aerobic" },
  { code: "tempo", family: "non_aerobic" },
  { code: "race_pace", family: "non_aerobic" },
  { code: "track", family: "context" },
];

describe("menuGroups", () => {
  it("one column per family, in catalogue order, with its mark and checked labels", () => {
    expect(menuGroups(CATALOGUE, ["track", "easy"])).toEqual([
      {
        id: "aerobic",
        mark: "partial",
        items: [
          { id: "easy", checked: true },
          { id: "long", checked: false },
        ],
      },
      {
        id: "non_aerobic",
        mark: "unchecked",
        items: [
          { id: "tempo", checked: false },
          { id: "race_pace", checked: false },
        ],
      },
      { id: "context", mark: "checked", items: [{ id: "track", checked: true }] },
    ]);
  });

  it("an empty catalogue gives no column", () => {
    expect(menuGroups([], ["easy"])).toEqual([]);
  });
});

describe("familyCheck", () => {
  const AEROBIC = ["easy", "recovery", "long"];

  it.each([
    [[], "unchecked"],
    [["tempo"], "unchecked"],
    [["recovery"], "partial"],
    [["easy", "recovery", "long", "tempo"], "checked"],
  ])("%j -> %s", (selected, expected) => {
    expect(familyCheck(AEROBIC, selected)).toBe(expected);
  });
});

describe("inCatalogueOrder", () => {
  it("puts the codes in catalogue order", () => {
    expect(inCatalogueOrder(["track", "easy", "race_pace"], CATALOGUE)).toEqual([
      "easy",
      "race_pace",
      "track",
    ]);
  });

  it("leaves out a code missing from the catalogue", () => {
    expect(inCatalogueOrder(["unknown", "long"], CATALOGUE)).toEqual(["long"]);
  });
});

describe("toggleLabel", () => {
  it("checks a label that is not checked", () => {
    expect(toggleLabel(["track"], "easy")).toEqual(["track", "easy"]);
  });

  it("unchecks a checked label", () => {
    expect(toggleLabel(["track", "easy"], "track")).toEqual(["easy"]);
  });
});
