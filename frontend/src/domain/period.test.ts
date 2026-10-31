import { describe, expect, it } from "vitest";

import { resolvePeriod, toSearchParams } from "@/domain/period";

// Wednesday 28/10/2026, 10:00 in the server's timezone. Current week: Monday 26/10.
const TODAY = new Date(2026, 9, 28, 10, 0);

describe("resolvePeriod: fixed presets", () => {
  it.each([
    ["4W", "2026-10-05"],
    ["12W", "2026-08-10"],
    ["6M", "2026-05-04"],
    ["1Y", "2025-11-03"],
  ])("%s starts on the Monday of its first week and ends today", (preset, from) => {
    expect(resolvePeriod({ period: preset }, TODAY, "12W")).toEqual({
      preset,
      from,
      to: "2026-10-28",
    });
  });

  it("on a Monday, the current week starts that day", () => {
    const monday = new Date(2026, 9, 26, 8, 0);

    expect(resolvePeriod({ period: "4W" }, monday, "12W").from).toBe("2026-10-05");
  });

  it("on a Sunday, the current week started six days before", () => {
    const sunday = new Date(2026, 10, 1, 23, 30);

    expect(resolvePeriod({ period: "4W" }, sunday, "12W")).toEqual({
      preset: "4W",
      from: "2026-10-05",
      to: "2026-11-01",
    });
  });

  it("is not shifted by the clock change (Paris, Sunday 25/10/2026)", () => {
    const afterClockChange = new Date(2026, 9, 25, 12, 0);

    expect(resolvePeriod({ period: "4W" }, afterClockChange, "12W").from).toBe("2026-09-28");
  });
});

describe("resolvePeriod: custom", () => {
  it("keeps the two dates of the URL", () => {
    const params = { period: "custom", from: "2026-01-01", to: "2026-03-31" };

    expect(resolvePeriod(params, TODAY, "12W")).toEqual({
      preset: "custom",
      from: "2026-01-01",
      to: "2026-03-31",
    });
  });

  it("accepts a single day", () => {
    const params = { period: "custom", from: "2026-05-25", to: "2026-05-25" };

    expect(resolvePeriod(params, TODAY, "12W").preset).toBe("custom");
  });
});

describe("resolvePeriod: missing or invalid URL falls back to the default preset", () => {
  it.each([
    ["no param", {}],
    ["unknown preset", { period: "2W" }],
    ["repeated param", { period: ["4W", "1Y"] }],
    ["custom without dates", { period: "custom" }],
    ["custom with one date", { period: "custom", from: "2026-01-01" }],
    ["custom, not YYYY-MM-DD", { period: "custom", from: "01/01/2026", to: "2026-03-31" }],
    ["custom, impossible date", { period: "custom", from: "2026-02-30", to: "2026-03-31" }],
    ["custom, from after to", { period: "custom", from: "2026-03-31", to: "2026-01-01" }],
  ])("%s", (_case, params) => {
    expect(resolvePeriod(params, TODAY, "12W")).toEqual({
      preset: "12W",
      from: "2026-08-10",
      to: "2026-10-28",
    });
  });
});

describe("toSearchParams", () => {
  it("writes a fixed preset", () => {
    expect(toSearchParams({ preset: "6M" })).toBe("period=6M");
  });

  it("writes custom dates that resolvePeriod reads back", () => {
    const search = toSearchParams({ preset: "custom", from: "2026-01-01", to: "2026-03-31" });
    const params = Object.fromEntries(new URLSearchParams(search));

    expect(search).toBe("period=custom&from=2026-01-01&to=2026-03-31");
    expect(resolvePeriod(params, TODAY, "12W")).toEqual({
      preset: "custom",
      from: "2026-01-01",
      to: "2026-03-31",
    });
  });
});
