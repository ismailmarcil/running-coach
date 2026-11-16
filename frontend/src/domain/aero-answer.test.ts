import { describe, expect, it } from "vitest";

import { parseAnswer } from "@/domain/aero-answer";

describe("parseAnswer", () => {
  it("keeps a text without any run in one piece", () => {
    expect(parseAnswer("Your trend is up 5.7 %.")).toEqual([{ kind: "text", text: "Your trend is up 5.7 %." }]);
  });

  it("turns a date followed by its marker into a link, without the marker", () => {
    expect(parseAnswer("the long run of Oct 14 [run:19] was your best")).toEqual([
      { kind: "text", text: "the long run of " },
      { kind: "run", text: "Oct 14", runId: 19 },
      { kind: "text", text: " was your best" },
    ]);
  });

  it("handles several runs, at the start and at the end of the text", () => {
    expect(parseAnswer("Sep 6 [run:7] then Nov 12 [run:27]")).toEqual([
      { kind: "run", text: "Sep 6", runId: 7 },
      { kind: "text", text: " then " },
      { kind: "run", text: "Nov 12", runId: 27 },
    ]);
  });

  it("removes a marker that has no date right before it", () => {
    expect(parseAnswer("Your long run [run:19] stood out, like [run:21].")).toEqual([
      { kind: "text", text: "Your long run stood out, like." },
    ]);
  });

  it("removes a lone marker next to a dated one", () => {
    expect(parseAnswer("On Oct 14 [run:19] and the next one [run:21], you")).toEqual([
      { kind: "text", text: "On " },
      { kind: "run", text: "Oct 14", runId: 19 },
      { kind: "text", text: " and the next one, you" },
    ]);
  });

  it("does not link a date without a marker", () => {
    expect(parseAnswer("around Oct 18, it eased back")).toEqual([
      { kind: "text", text: "around Oct 18, it eased back" },
    ]);
  });

  it("gives nothing for an empty text", () => {
    expect(parseAnswer("")).toEqual([]);
  });
});
