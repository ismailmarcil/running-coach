import { describe, expect, it } from "vitest";

import { bandBounds } from "@/domain/hr-band";

describe("bandBounds", () => {
  it("two bounds: a closed range", () => {
    expect(bandBounds(75, 80)).toEqual({ kind: "range", from: 75, to: 80 });
    expect(bandBounds(155, 165)).toEqual({ kind: "range", from: 155, to: 165 }); // bpm
  });

  it("no lower bound: the open band below", () => {
    expect(bandBounds(null, 50)).toEqual({ kind: "below", to: 50 });
  });

  it("no upper bound: the open band above", () => {
    expect(bandBounds(100, null)).toEqual({ kind: "above", from: 100 });
  });

  it("a bound of 0 is a bound, not a missing one", () => {
    expect(bandBounds(0, 5)).toEqual({ kind: "range", from: 0, to: 5 });
  });

  it("no bound at all: nothing to write", () => {
    expect(bandBounds(null, null)).toBeNull();
  });
});
