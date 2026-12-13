import { describe, expect, it } from "vitest";

import {
  activityHref,
  pageHref,
  resolveBack,
  toQueryString,
  withBack,
} from "@/domain/query-string";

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

describe("pageHref", () => {
  it("adds the query to the page's path, or nothing", () => {
    expect(pageHref("progress", "period=4W")).toBe("/progress?period=4W");
    expect(pageHref("progress", "")).toBe("/progress");
    expect(pageHref("overview", "period=4W")).toBe("/?period=4W");
    expect(pageHref("overview", "")).toBe("/");
  });
});

describe("activityHref", () => {
  it("no query: the run's path only", () => {
    expect(activityHref(27, "")).toBe("/activities/27");
  });

  it("adds the query as it is", () => {
    expect(activityHref(27, "period=12W&labels=easy&labels=long")).toBe(
      "/activities/27?period=12W&labels=easy&labels=long",
    );
  });

  it("keeps back=progress: the neighbour's \"←\" returns to the same page", () => {
    expect(activityHref(27, "period=custom&from=2026-10-01&to=2026-10-31&back=progress")).toBe(
      "/activities/27?period=custom&from=2026-10-01&to=2026-10-31&back=progress",
    );
  });
});

describe("withBack and resolveBack", () => {
  it("a run opened from Progress returns to Progress in the same state", () => {
    const search = withBack("period=12W&ef_labels=long&ef_unlabelled=true", "progress");
    expect(search).toBe("period=12W&ef_labels=long&ef_unlabelled=true&back=progress");
    expect(resolveBack(Object.fromEntries(new URLSearchParams(search)))).toEqual({
      page: "progress",
      href: "/progress?period=12W&ef_labels=long&ef_unlabelled=true",
    });
  });

  it("keeps both card filters of Progress (EF and heart-rate band) on the way back", () => {
    // The Progress page builds its run links from its whole query (toQueryString).
    const query = toQueryString({
      period: "6M",
      ef_labels: ["easy", "long"],
      hr_labels: "tempo",
      hr_unlabelled: "true",
    });
    const search = withBack(query, "progress");
    expect(search).toBe("period=6M&ef_labels=easy&ef_labels=long&hr_labels=tempo&hr_unlabelled=true&back=progress");
    const params = new URLSearchParams(search);
    const searchParams = {
      period: params.get("period") ?? undefined,
      ef_labels: params.getAll("ef_labels"),
      hr_labels: params.getAll("hr_labels"),
      hr_unlabelled: params.get("hr_unlabelled") ?? undefined,
      back: params.get("back") ?? undefined,
    };
    expect(resolveBack(searchParams)).toEqual({
      page: "progress",
      href: "/progress?period=6M&ef_labels=easy&ef_labels=long&hr_labels=tempo&hr_unlabelled=true",
    });
  });

  it("keeps a custom period: back never collides with from and to", () => {
    expect(
      resolveBack({ period: "custom", from: "2026-10-01", to: "2026-10-31", back: "progress" }),
    ).toEqual({
      page: "progress",
      href: "/progress?period=custom&from=2026-10-01&to=2026-10-31",
    });
  });

  it("no back, or an unknown one: the Overview, with its query", () => {
    expect(resolveBack({ period: "12W", labels: ["easy", "long"] })).toEqual({
      page: "overview",
      href: "/?period=12W&labels=easy&labels=long",
    });
    expect(resolveBack({ back: "elsewhere" })).toEqual({ page: "overview", href: "/" });
    expect(resolveBack({})).toEqual({ page: "overview", href: "/" });
  });
});
