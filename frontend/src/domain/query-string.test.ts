import { describe, expect, it } from "vitest";

import { toQueryString } from "@/domain/query-string";

describe("toQueryString", () => {
  it("no parameter: empty string", () => {
    expect(toQueryString({})).toBe("");
    expect(toQueryString({ period: undefined })).toBe("");
  });

  it("single parameters", () => {
    expect(toQueryString({ period: "custom", from: "2026-10-01", to: "2026-10-31" })).toBe(
      "period=custom&from=2026-10-01&to=2026-10-31",
    );
  });

  it("a repeated parameter gives one entry per value, in order", () => {
    expect(toQueryString({ period: "12W", labels: ["a", "b"], unlabelled: "true" })).toBe(
      "period=12W&labels=a&labels=b&unlabelled=true",
    );
  });
});
