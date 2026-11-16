import { describe, expect, it } from "vitest";

import {
  AERO_STATES,
  ANCHOR_SPRINGS,
  type AeroParams,
  FLOAT_SPRING,
  PANEL_SPRING,
  PLACING_SPRING,
  anchorFor,
  approachParams,
  isCardWatched,
  isInMiddleBand,
  staysSpoken,
  targetParams,
  targetState,
} from "@/domain/aero-states";

const REST: AeroParams = { ...AERO_STATES.rest, vis: 1, dull: 0 };
const CALM = { disabled: false, errorShown: false };
const ATTENTIVE: AeroParams = { ...AERO_STATES.attentive, vis: 1, dull: 0 };

describe("AERO_STATES", () => {
  it("has the values of design.md §9.2", () => {
    expect(AERO_STATES.rest).toEqual({
      size: 0.56, sag: 0.8, amp: 0.018, speed: 0.3, op: 0.34, blur: 0.5, pulse: 0, breath: 0.028, jit: 0,
    });
    expect(AERO_STATES.think.amp).toBe(0.13);
    expect(AERO_STATES.error.sag).toBe(0.35);
  });

  it("uses the size of variant A for speak (0.42, not the mockup's 0.56)", () => {
    expect(AERO_STATES.speak.size).toBe(0.42);
  });
});

describe("approachParams", () => {
  it("does not move when no time has passed", () => {
    expect(approachParams(REST, ATTENTIVE, 0)).toEqual(REST);
  });

  it("covers 1 − e^(−5.5 dt) of the way: about 60 % in 170 ms", () => {
    const next = approachParams(REST, ATTENTIVE, 0.17);
    const share = (next.size - REST.size) / (ATTENTIVE.size - REST.size);
    expect(share).toBeCloseTo(1 - Math.exp(-5.5 * 0.17), 10);
    expect(share).toBeGreaterThan(0.6);
    expect(share).toBeLessThan(0.62);
  });

  it("moves dull like the other parameters", () => {
    const next = approachParams(REST, { ...REST, dull: 1 }, 0.17);
    expect(next.dull).toBeCloseTo(1 - Math.exp(-5.5 * 0.17), 10);
  });

  it("moves vis faster than the rest (rate 24)", () => {
    const next = approachParams(REST, { ...REST, vis: 0 }, 0.05);
    expect(next.vis).toBeCloseTo(Math.exp(-24 * 0.05), 10);
  });

  it("gives the same result in two short frames as in one long frame", () => {
    const twoFrames = approachParams(approachParams(REST, ATTENTIVE, 0.008), ATTENTIVE, 0.008);
    const oneFrame = approachParams(REST, ATTENTIVE, 0.016);
    expect(twoFrames.op).toBeCloseTo(oneFrame.op, 10);
  });

  it("reaches the target after a few seconds and stays there", () => {
    let params = REST;
    for (let frame = 0; frame < 300; frame++) {
      params = approachParams(params, ATTENTIVE, 0.016);
    }
    expect(params.size).toBeCloseTo(ATTENTIVE.size, 6);
    expect(params.sag).toBeCloseTo(0, 6);
    expect(params.op).toBeCloseTo(ATTENTIVE.op, 6);
  });

  it("leaves its input untouched", () => {
    const before = { ...REST };
    approachParams(REST, ATTENTIVE, 0.1);
    expect(REST).toEqual(before);
  });
});

describe("isCardWatched", () => {
  it("with a mouse: only the pointer on the card counts", () => {
    expect(isCardWatched(true, false, false)).toBe(true);
    expect(isCardWatched(false, false, true)).toBe(false); // the middle band is for touch
  });

  it("by touch: the card in the middle band counts", () => {
    expect(isCardWatched(false, true, true)).toBe(true);
    expect(isCardWatched(false, true, false)).toBe(false);
  });
});

describe("isInMiddleBand", () => {
  // Screen of 1000 px: the band goes from 450 to 550.
  it("is true when the card crosses the band", () => {
    expect(isInMiddleBand(300, 500, 1000)).toBe(true);
    expect(isInMiddleBand(500, 900, 1000)).toBe(true);
    expect(isInMiddleBand(100, 900, 1000)).toBe(true);
  });

  it("is false when the card is above or below the band", () => {
    expect(isInMiddleBand(100, 450, 1000)).toBe(false);
    expect(isInMiddleBand(550, 900, 1000)).toBe(false);
  });
});

describe("targetState", () => {
  it("rests by default and becomes attentive when the card is watched", () => {
    expect(targetState("idle", false, false, false)).toBe("rest");
    expect(targetState("idle", true, false, false)).toBe("attentive");
  });

  it("thinks while waiting, watched or not", () => {
    expect(targetState("thinking", false, false, false)).toBe("think");
    expect(targetState("thinking", true, true, false)).toBe("think");
  });

  it("stays at rest after having spoken, even on a watched card", () => {
    expect(targetState("idle", true, true, false)).toBe("rest");
  });

  it("is in error while it bursts", () => {
    expect(targetState("burst", true, false, false)).toBe("error");
  });

  it("no longer rises on a watched card once turned off", () => {
    expect(targetState("idle", true, false, true)).toBe("rest");
    expect(targetState("thinking", true, false, true)).toBe("think");
  });

  it("follows the panel: attentive while landing and spreading, speak when open, rest when closing", () => {
    expect(targetState("placing", false, false, false)).toBe("attentive");
    expect(targetState("morphing", false, false, false)).toBe("attentive");
    expect(targetState("open", true, false, false)).toBe("speak");
    expect(targetState("closing", true, false, false)).toBe("rest");
  });
});

describe("staysSpoken", () => {
  it("lasts while the card is watched, and ends when it is not", () => {
    expect(staysSpoken(true, true)).toBe(true);
    expect(staysSpoken(true, false)).toBe(false);
    expect(staysSpoken(false, true)).toBe(false);
  });
});

describe("targetParams", () => {
  it("gives the parameters of the state, visible", () => {
    expect(targetParams("think", "thinking", false, CALM)).toEqual({ ...AERO_STATES.think, vis: 1, dull: 0 });
    expect(targetParams("rest", "idle", false, CALM)).toEqual({ ...AERO_STATES.rest, vis: 1, dull: 0 });
  });

  it("gives a hovered drop at rest the attentive shape, at size 0.68", () => {
    expect(targetParams("rest", "idle", true, CALM)).toEqual({ ...AERO_STATES.attentive, size: 0.68, vis: 1, dull: 0 });
  });

  it("hides the drop while the panel spreads or folds", () => {
    expect(targetParams("attentive", "morphing", false, CALM).vis).toBe(0);
    expect(targetParams("rest", "closing", false, CALM).vis).toBe(0);
    expect(targetParams("rest", "closing", true, CALM)).toEqual({ ...AERO_STATES.rest, vis: 0, dull: 0 }); // no hover shape
    expect(targetParams("speak", "open", false, CALM).vis).toBe(1);
    expect(targetParams("attentive", "placing", false, CALM).vis).toBe(1);
  });

  it("turned off: dull, 15 % more transparent, and no hover shape", () => {
    const off = { disabled: true, errorShown: false };
    expect(targetParams("rest", "idle", true, off)).toEqual({ ...AERO_STATES.rest, op: 0.34 * 0.85, vis: 1, dull: 1 });
    expect(targetParams("speak", "open", false, off).op).toBeCloseTo(0.85, 10);
    expect(targetParams("speak", "open", false, off).dull).toBe(1);
  });

  it("in error: dull during the burst, 0.65 while the error panel is open", () => {
    expect(targetParams("error", "burst", false, CALM).dull).toBe(1);
    expect(targetParams("speak", "open", false, { disabled: false, errorShown: true }).dull).toBe(0.65);
    expect(targetParams("speak", "open", false, CALM).dull).toBe(0);
  });

  it("ignores the hover in the other states", () => {
    expect(targetParams("attentive", "idle", true, CALM).size).toBe(0.72);
    expect(targetParams("think", "thinking", true, CALM).size).toBe(0.78);
  });
});

describe("springs", () => {
  it("have the values of design.md §9.4", () => {
    expect(ANCHOR_SPRINGS.rest).toEqual({ stiffness: 12, dampingRatio: 1 });
    expect(ANCHOR_SPRINGS.attentive).toEqual({ stiffness: 20, dampingRatio: 1 });
    expect(ANCHOR_SPRINGS.think).toEqual({ stiffness: 42, dampingRatio: 1 });
    expect(ANCHOR_SPRINGS.error).toEqual({ stiffness: 42, dampingRatio: 1 });
    expect(FLOAT_SPRING).toEqual({ stiffness: 55, dampingRatio: 0.32 });
    expect(PLACING_SPRING).toEqual({ stiffness: 130, dampingRatio: 0.78 });
    expect(PANEL_SPRING).toEqual({ stiffness: 75, dampingRatio: 0.62 });
  });
});

describe("anchorFor", () => {
  it("ties the drop to its corner at rest and to the title otherwise", () => {
    expect(anchorFor("idle", "rest")).toEqual({ place: "corner", spring: ANCHOR_SPRINGS.rest });
    expect(anchorFor("idle", "attentive")).toEqual({ place: "title", spring: ANCHOR_SPRINGS.attentive });
    expect(anchorFor("thinking", "think")).toEqual({ place: "title", spring: ANCHOR_SPRINGS.think });
    expect(anchorFor("burst", "error")).toEqual({ place: "title", spring: ANCHOR_SPRINGS.error });
  });

  it("sends it to the spreading point, then to the corner of the panel", () => {
    expect(anchorFor("placing", "attentive")).toEqual({ place: "spread", spring: PLACING_SPRING });
    expect(anchorFor("morphing", "attentive")).toEqual({ place: "panel", spring: PANEL_SPRING });
    expect(anchorFor("open", "speak")).toEqual({ place: "panel", spring: PANEL_SPRING });
    expect(anchorFor("closing", "rest")).toEqual({ place: "panel", spring: PANEL_SPRING });
  });
});
