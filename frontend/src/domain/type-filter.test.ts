import { describe, expect, it } from "vitest";

import {
  EF_FILTER_PREFIX,
  EMPTY_TYPE_FILTER,
  resolveTypeFilter,
  summarizeTypeFilter,
  toggleFamily,
  withTypeFilter,
} from "@/domain/type-filter";

const AEROBIC = ["easy", "recovery", "long"];

describe("resolveTypeFilter", () => {
  it("no parameter: nothing checked", () => {
    expect(resolveTypeFilter({ period: "12W" })).toEqual(EMPTY_TYPE_FILTER);
  });

  it("a single label comes as a string", () => {
    expect(resolveTypeFilter({ labels: "easy" })).toEqual({ labels: ["easy"], unlabelled: false });
  });

  it("a repeated label comes as an array", () => {
    expect(resolveTypeFilter({ labels: ["easy", "long"], unlabelled: "true" })).toEqual({
      labels: ["easy", "long"],
      unlabelled: true,
    });
  });

  it("drops duplicates and empty values", () => {
    expect(resolveTypeFilter({ labels: ["easy", "", "easy"] }).labels).toEqual(["easy"]);
  });

  it("keeps an unknown code: the API matches no run with it", () => {
    expect(resolveTypeFilter({ labels: "unknown" }).labels).toEqual(["unknown"]);
  });

  it("only 'true' checks Unlabelled", () => {
    expect(resolveTypeFilter({ unlabelled: "1" }).unlabelled).toBe(false);
    expect(resolveTypeFilter({ unlabelled: ["true", "true"] }).unlabelled).toBe(false);
  });
});

describe("prefixed filter (a card's own parameters)", () => {
  it("reads only the prefixed parameters", () => {
    const query = { labels: "tempo", ef_labels: ["easy", "long"], ef_unlabelled: "true" };
    expect(resolveTypeFilter(query, EF_FILTER_PREFIX)).toEqual({
      labels: ["easy", "long"],
      unlabelled: true,
    });
    expect(resolveTypeFilter(query)).toEqual({ labels: ["tempo"], unlabelled: false });
  });

  it("writes prefixed parameters, read back with the same prefix", () => {
    const filter = { labels: ["long"], unlabelled: true };
    const search = withTypeFilter("period=12W", filter, EF_FILTER_PREFIX);
    expect(search).toBe("period=12W&ef_labels=long&ef_unlabelled=true");
    expect(
      resolveTypeFilter(Object.fromEntries(new URLSearchParams(search)), EF_FILTER_PREFIX),
    ).toEqual(filter);
  });
});

describe("withTypeFilter", () => {
  it("adds one 'labels' per label after the period, and unlabelled", () => {
    expect(withTypeFilter("period=12W", { labels: ["easy", "long"], unlabelled: true })).toBe(
      "period=12W&labels=easy&labels=long&unlabelled=true",
    );
  });

  it("an empty filter leaves the period alone", () => {
    expect(withTypeFilter("period=custom&from=2026-10-01&to=2026-10-31", EMPTY_TYPE_FILTER)).toBe(
      "period=custom&from=2026-10-01&to=2026-10-31",
    );
  });

  it("is read back by resolveTypeFilter", () => {
    const filter = { labels: ["race_pace", "track"], unlabelled: true };
    const params = new URLSearchParams(withTypeFilter("period=4W", filter));

    expect(
      resolveTypeFilter({ labels: params.getAll("labels"), unlabelled: params.get("unlabelled") ?? undefined }),
    ).toEqual(filter);
  });
});

describe("toggleFamily", () => {
  const CATALOGUE = [
    { code: "easy", family: "aerobic" },
    { code: "recovery", family: "aerobic" },
    { code: "long", family: "aerobic" },
    { code: "tempo", family: "non_aerobic" },
  ];

  it("checks the whole family when none is checked", () => {
    expect(toggleFamily(["tempo"], CATALOGUE, "aerobic")).toEqual(["tempo", "easy", "recovery", "long"]);
  });

  it("checks the rest of the family when part of it is checked", () => {
    expect(toggleFamily(["long"], CATALOGUE, "aerobic")).toEqual(["long", "easy", "recovery"]);
  });

  it("unchecks the whole family when all of it is checked, other labels stay", () => {
    expect(toggleFamily(["easy", "tempo", "recovery", "long"], CATALOGUE, "aerobic")).toEqual(["tempo"]);
  });
});

describe("summarizeTypeFilter", () => {
  it("nothing checked: all runs", () => {
    expect(summarizeTypeFilter([], false)).toEqual({ kind: "all" });
  });

  it("up to 3: the names, Unlabelled counting as one", () => {
    expect(summarizeTypeFilter(["easy", "long"], true)).toEqual({
      kind: "names",
      labels: ["easy", "long"],
      unlabelled: true,
    });
    expect(summarizeTypeFilter([], true)).toEqual({ kind: "names", labels: [], unlabelled: true });
  });

  it("more than 3: the count", () => {
    expect(summarizeTypeFilter(["easy", "long", "trail"], true)).toEqual({ kind: "count", count: 4 });
    expect(summarizeTypeFilter(AEROBIC.concat("tempo"), false)).toEqual({ kind: "count", count: 4 });
  });
});
