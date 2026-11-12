import { describe, expect, it } from "vitest";

import { runTypesText } from "@/domain/run-types-text";

describe("runTypesText", () => {
  it("no label: nothing to name", () => {
    expect(runTypesText([])).toEqual({ shown: [], more: 0 });
  });

  it("up to 3 labels: all named", () => {
    expect(runTypesText(["race_pace", "track"])).toEqual({ shown: ["race_pace", "track"], more: 0 });
    expect(runTypesText(["easy", "long", "trail"])).toEqual({
      shown: ["easy", "long", "trail"],
      more: 0,
    });
  });

  it("more than 3: the first 3, then how many more (mockup: 'and 2 more')", () => {
    expect(runTypesText(["easy", "long", "trail", "strides", "commute"])).toEqual({
      shown: ["easy", "long", "trail"],
      more: 2,
    });
  });
});
