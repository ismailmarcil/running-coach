// Aero's states (design.md §9.2): the tuning file. Each state is a set of 9 shape
// parameters; the drop goes from one to the other by interpolation, a little at each frame.
// Then, which state the drop should be in, from the situation (what the user is doing).
// Pure: no React, no DOM.

export type AeroStateName = "rest" | "attentive" | "think" | "speak" | "error";

/** The 9 parameters of a state. */
export type AeroStateParams = {
  size: number; // radius, relative to the base radius R0
  sag: number; // how much the drop slumps, as if resting on the ground
  amp: number; // amplitude of the ripples of the edge
  speed: number; // speed of the ripples
  op: number; // opacity, 0 to 1
  blur: number; // blur, in px
  pulse: number; // fast pulsation of the radius
  breath: number; // slow breathing of the radius
  jit: number; // small movement in place
};

/** The current, interpolated parameters: those of a state, plus the visibility and the dullness. */
export type AeroParams = AeroStateParams & {
  vis: number; // 1: drawn, 0: shrunk to nothing (while the panel takes its place)
  dull: number; // 0: accent colour, 1: muted colour (error, Aero turned off)
};

/** design.md §9.2, value for value ("speak" is 0.42: variant A, the drop at the panel's corner). */
export const AERO_STATES: Record<AeroStateName, AeroStateParams> = {
  rest: { size: 0.56, sag: 0.8, amp: 0.018, speed: 0.3, op: 0.34, blur: 0.5, pulse: 0, breath: 0.028, jit: 0 },
  attentive: { size: 0.72, sag: 0, amp: 0.012, speed: 0.45, op: 0.96, blur: 0, pulse: 0, breath: 0.012, jit: 0 },
  think: { size: 0.78, sag: 0, amp: 0.13, speed: 0.7, op: 0.9, blur: 0, pulse: 0, breath: 0, jit: 0 },
  speak: { size: 0.42, sag: 0, amp: 0.022, speed: 0.8, op: 1, blur: 0, pulse: 0.04, breath: 0, jit: 1 },
  error: { size: 0.74, sag: 0.35, amp: 0.03, speed: 0.4, op: 0.8, blur: 0, pulse: 0, breath: 0, jit: 0 },
};

/** Interpolation rates, per second: about 60 % of the way in 170 ms; `vis` goes faster. */
const RATE = 5.5;
const VIS_RATE = 24;

/**
 * One frame of interpolation: every parameter moves towards its target by
 * `(target − current) × (1 − e^(−rate × dt))`, dt in seconds. Written with an exponential,
 * the result does not depend on the frame rate: two frames of 8 ms equal one of 16 ms.
 * Returns new parameters; `current` is left untouched.
 */
export function approachParams(current: AeroParams, target: AeroParams, dt: number): AeroParams {
  const share = 1 - Math.exp(-RATE * dt);
  const visShare = 1 - Math.exp(-VIS_RATE * dt);
  const toward = (from: number, to: number) => from + (to - from) * share;
  return {
    size: toward(current.size, target.size),
    sag: toward(current.sag, target.sag),
    amp: toward(current.amp, target.amp),
    speed: toward(current.speed, target.speed),
    op: toward(current.op, target.op),
    blur: toward(current.blur, target.blur),
    pulse: toward(current.pulse, target.pulse),
    breath: toward(current.breath, target.breath),
    jit: toward(current.jit, target.jit),
    vis: current.vis + (target.vis - current.vis) * visShare,
    dull: toward(current.dull, target.dull),
  };
}

/**
 * Where the scenario is (design.md §9.5):
 * - idle: nothing asked;
 * - thinking: waiting for Aero's answer after a click;
 * - burst: the answer is an error, the drop bursts before the error panel opens;
 * - placing: the answer is there, the drop goes and lands where the panel will spread;
 * - morphing: the drop spreads and becomes the panel;
 * - open: the panel is open, the drop sits, small, at its corner;
 * - closing: the panel folds back into a drop.
 */
export type AeroPhase = "idle" | "thinking" | "burst" | "placing" | "morphing" | "open" | "closing";

/** A card's box on the screen, in px (a DOMRect fits). */
export type ScreenBox = { top: number; bottom: number; left: number; right: number };

/**
 * Which card is "watched" (design.md §9.2), among the targets of the page: its index in
 * `boxes`, or null. With a mouse: the card under the pointer. By touch (no hover, or a narrow
 * screen): among the cards that cross the middle band of the screen, the one whose centre is
 * closest to the middle of the screen. A null box: a card not found in the page.
 */
export function watchedTarget(
  boxes: (ScreenBox | null)[],
  mouse: { x: number; y: number } | null,
  touch: boolean,
  viewportHeight: number,
): number | null {
  if (mouse !== null) {
    const under = boxes.findIndex(
      (box) =>
        box !== null && mouse.x >= box.left && mouse.x <= box.right && mouse.y >= box.top && mouse.y <= box.bottom,
    );
    if (under !== -1) {
      return under;
    }
  }
  if (!touch) {
    return null;
  }
  const middle = viewportHeight / 2;
  let closest: number | null = null;
  let closestDistance = Infinity;
  for (const [index, box] of boxes.entries()) {
    if (box === null || !isInMiddleBand(box.top, box.bottom, viewportHeight)) {
      continue;
    }
    const distance = Math.abs((box.top + box.bottom) / 2 - middle);
    if (distance < closestDistance) {
      closest = index;
      closestDistance = distance;
    }
  }
  return closest;
}

/** The card crosses the band from 45 % to 55 % of the screen's height (tops in screen px). */
export function isInMiddleBand(cardTop: number, cardBottom: number, viewportHeight: number): boolean {
  return cardTop < viewportHeight * 0.55 && cardBottom > viewportHeight * 0.45;
}

/**
 * The "already spoken" rule, by target: once Aero has spoken about a card, it stays so until
 * that card is no longer watched. Meanwhile the drop does not become attentive again for it:
 * it would rise right under the pointer, as if asking for attention. Another card watched
 * ends the rule: the drop may rise towards it. Targets by their `data-aero-target`; null: none.
 */
export function staysSpoken(spoken: string | null, watched: string | null): string | null {
  return spoken !== null && spoken === watched ? spoken : null;
}

/**
 * Key of a question that depends on a period and a type filter (the EF card of Progress):
 * same dates and same labels, same question. The labels are sorted: their order in the URL
 * does not change the question.
 */
export function periodFilterKey(
  period: { from: string; to: string },
  filter: { labels: string[]; unlabelled: boolean },
): string {
  return [period.from, period.to, [...filter.labels].sort().join(","), filter.unlabelled].join("|");
}

/**
 * Key of the question about one run (the Activity page): its id and its labels. A label
 * changed, a new question (the answer depends on the labels); their order does not count.
 */
export function activityKey(id: string, labels: readonly string[]): string {
  return [id, [...labels].sort().join(",")].join("|");
}

/**
 * The state the drop goes to, from the situation. Turned off (`disabled`), Aero no longer
 * rises when the card is watched: it has nothing to say.
 */
export function targetState(
  phase: AeroPhase,
  cardWatched: boolean,
  spoken: boolean,
  disabled: boolean,
): AeroStateName {
  switch (phase) {
    case "thinking":
      return "think";
    case "burst":
      return "error";
    case "placing":
    case "morphing":
      return "attentive";
    case "open":
      return "speak";
    case "closing":
      return "rest";
    case "idle":
      return cardWatched && !spoken && !disabled ? "attentive" : "rest";
  }
}

/** Size of the drop hovered in its corner: attentive, a little smaller (0.68 instead of 0.72). */
const HOVERED_SIZE = 0.68;

/** What Aero's last answers change in the look of the drop. */
export type AeroMood = {
  /** A "disabled" answer was received: so it stays for as long as the page lives. */
  disabled: boolean;
  /** The open panel shows an error. */
  errorShown: boolean;
};

/** Opacity of a turned-off drop, relative to its state's. */
const DISABLED_OPACITY = 0.85;
/** Dullness while the error panel is open (1 during the burst itself). */
const ERROR_SHOWN_DULL = 0.65;

/**
 * The parameters the drop goes to: those of the state, with these adjustments.
 * - At rest with nothing asked, the mouse on the drop itself gives it the attentive shape
 *   (the state stays "rest": the drop does not leave its corner). Not when turned off.
 * - While the panel spreads or folds, the drop is not drawn (`vis` 0): the panel is the drop.
 * - Turned off: a little more transparent, and dull. In error: dull during the burst, a
 *   little less while its panel is open.
 */
export function targetParams(
  state: AeroStateName,
  phase: AeroPhase,
  hovered: boolean,
  mood: AeroMood,
): AeroParams {
  if (state === "rest" && phase === "idle" && hovered && !mood.disabled) {
    return { ...AERO_STATES.attentive, size: HOVERED_SIZE, vis: 1, dull: 0 };
  }
  const params = AERO_STATES[state];
  let dull = 0;
  if (mood.disabled || state === "error") {
    dull = 1;
  } else if (mood.errorShown) {
    dull = ERROR_SHOWN_DULL;
  }
  return {
    ...params,
    op: mood.disabled ? params.op * DISABLED_OPACITY : params.op,
    vis: phase === "morphing" || phase === "closing" ? 0 : 1,
    dull,
  };
}

/** Tuning of a spring (the same fields as SpringTuning of domain/spring.ts, which fits). */
export type AeroSpring = { stiffness: number; dampingRatio: number };

/**
 * Where the drop is tied (design.md §9.4): its rest corner, next to the card's title, the
 * point where it lands before spreading, or the top left corner of the panel.
 */
export type AnchorPlace = "corner" | "title" | "spread" | "panel";

/** The spring to the corner and to the title, by state: slow return, gentle rise, quicker to think. */
export const ANCHOR_SPRINGS: Record<Exclude<AeroStateName, "speak">, AeroSpring> = {
  rest: { stiffness: 12, dampingRatio: 1 },
  attentive: { stiffness: 20, dampingRatio: 1 },
  think: { stiffness: 42, dampingRatio: 1 },
  error: { stiffness: 42, dampingRatio: 1 },
};

/** Landing before spreading: stiff, with a hint of overshoot. */
export const PLACING_SPRING: AeroSpring = { stiffness: 130, dampingRatio: 0.78 };

/** At the corner of the panel: it overshoots a little, which reads as liquid. */
export const PANEL_SPRING: AeroSpring = { stiffness: 75, dampingRatio: 0.62 };

/** The floating spring, shaken by the scroll while the drop is in its corner: it oscillates. */
export const FLOAT_SPRING: AeroSpring = { stiffness: 55, dampingRatio: 0.32 };

/** Where the drop is tied and with which spring, from the phase and the state. */
export function anchorFor(phase: AeroPhase, state: AeroStateName): { place: AnchorPlace; spring: AeroSpring } {
  if (phase === "placing") {
    return { place: "spread", spring: PLACING_SPRING };
  }
  if (phase === "morphing" || phase === "open" || phase === "closing" || state === "speak") {
    return { place: "panel", spring: PANEL_SPRING };
  }
  return { place: state === "rest" ? "corner" : "title", spring: ANCHOR_SPRINGS[state] };
}
