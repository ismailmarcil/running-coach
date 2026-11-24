import { describe, expect, it } from "vitest";

import {
  AERO_STATES,
  ANCHOR_SPRINGS,
  type AeroParams,
  FLOAT_SPRING,
  PANEL_SPRING,
  PLACING_SPRING,
  activityKey,
  anchorFor,
  approachParams,
  isInMiddleBand,
  periodFilterKey,
  staysSpoken,
  targetParams,
  targetState,
  watchedTarget,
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

describe("watchedTarget", () => {
  // Screen of 1000 px high: the middle band goes from 450 to 550, the middle is at 500.
  const box = (top: number, bottom: number) => ({ top, bottom, left: 0, right: 400 });

  it("with a mouse: the card under the pointer, whichever it is", () => {
    const boxes = [box(0, 300), box(320, 700)];
    expect(watchedTarget(boxes, { x: 100, y: 100 }, false, 1000)).toBe(0);
    expect(watchedTarget(boxes, { x: 100, y: 500 }, false, 1000)).toBe(1);
  });

  it("with a mouse: no card when the pointer is on none, even a card in the middle band", () => {
    expect(watchedTarget([box(320, 700)], { x: 500, y: 500 }, false, 1000)).toBeNull();
    expect(watchedTarget([box(320, 700)], null, false, 1000)).toBeNull();
  });

  it("by touch: the card in the middle band", () => {
    expect(watchedTarget([box(0, 300), box(400, 600)], null, true, 1000)).toBe(1);
    expect(watchedTarget([box(0, 300), box(600, 900)], null, true, 1000)).toBeNull();
  });

  it("by touch, several cards in the band: the one whose centre is closest to the middle", () => {
    // Centres: 350 (150 px from the middle) and 600 (100 px): the second one.
    expect(watchedTarget([box(0, 700), box(460, 740)], null, true, 1000)).toBe(1);
    // Same cards, the other way round: the index follows the card.
    expect(watchedTarget([box(460, 740), box(0, 700)], null, true, 1000)).toBe(0);
  });

  it("by touch, the card under the pointer first (a narrow screen with a mouse)", () => {
    expect(watchedTarget([box(0, 300), box(400, 600)], { x: 100, y: 100 }, true, 1000)).toBe(0);
  });

  it("skips the cards not found in the page", () => {
    expect(watchedTarget([null, box(400, 600)], null, true, 1000)).toBe(1);
    expect(watchedTarget([null], { x: 100, y: 500 }, true, 1000)).toBeNull();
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
  it("lasts while the card Aero spoke about is watched, and ends when it is not", () => {
    expect(staysSpoken("progress-ef", "progress-ef")).toBe("progress-ef");
    expect(staysSpoken("progress-ef", null)).toBeNull();
    expect(staysSpoken(null, "progress-ef")).toBeNull();
  });

  it("is by target: another card watched ends it, the drop may rise towards that one", () => {
    expect(staysSpoken("activity", "other")).toBeNull();
  });
});

describe("activityKey", () => {
  it("does not depend on the order of the labels", () => {
    expect(activityKey("27", ["easy", "hilly"])).toBe(activityKey("27", ["hilly", "easy"]));
  });

  it("changes with the run or its labels", () => {
    const key = activityKey("27", ["easy"]);
    expect(activityKey("28", ["easy"])).not.toBe(key);
    expect(activityKey("27", ["easy", "hilly"])).not.toBe(key);
    expect(activityKey("27", [])).not.toBe(key);
  });
});

describe("periodFilterKey", () => {
  const period = { from: "2026-09-01", to: "2026-11-23" };

  it("does not depend on the order of the labels", () => {
    expect(periodFilterKey(period, { labels: ["easy", "long"], unlabelled: true })).toBe(
      periodFilterKey(period, { labels: ["long", "easy"], unlabelled: true }),
    );
  });

  it("changes with the dates, the labels or the unlabelled runs", () => {
    const key = periodFilterKey(period, { labels: ["easy"], unlabelled: true });
    expect(periodFilterKey({ ...period, to: "2026-11-24" }, { labels: ["easy"], unlabelled: true })).not.toBe(key);
    expect(periodFilterKey(period, { labels: ["long"], unlabelled: true })).not.toBe(key);
    expect(periodFilterKey(period, { labels: ["easy"], unlabelled: false })).not.toBe(key);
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
