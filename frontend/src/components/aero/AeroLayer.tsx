"use client"; // client component: it runs the animation loop and listens to the pointer, the keyboard and the scroll

import { useCallback, useEffect, useRef, useState } from "react";

import { AeroBlob, type AeroBlobHandle } from "@/components/aero/AeroBlob";
import { AeroPanel, type AeroPanelHandle } from "@/components/aero/AeroPanel";
import { BURST_SECONDS, advancePhase, baseRadius, jitterOffset, type Point } from "@/domain/aero-shape";
import {
  AERO_STATES,
  type AeroParams,
  type AeroPhase,
  FLOAT_SPRING,
  anchorFor,
  approachParams,
  staysSpoken,
  targetParams,
  targetState,
  watchedTarget,
} from "@/domain/aero-states";
import { type SpringState, stepSpring } from "@/domain/spring";
import { useAnimationLoop } from "@/hooks/useAnimationLoop";
import type { AeroAnswer } from "@/lib/api/types";

/**
 * A place of the page where Aero can be asked a question (spec: « Front : Aero sur la page
 * Activité »). Given by the page (a server component): everything is already translated, and
 * the action is already bound to its arguments, so the layer knows nothing of any page.
 */
export type AeroPlace = {
  /** Value of the card's `data-aero-target`; in the card, `data-aero-title` marks its title. */
  target: string;
  /** The Server Action that asks for Aero's text, bound by the page (`.bind`). */
  ask: () => Promise<AeroAnswer>;
  /** What identifies the question: a new key, a new question (the old answer is not shown). */
  key: string;
  /** Subtitle of the panel: what Aero analyses. */
  subject: string;
  /** Accessible text of the drop, for this place. */
  label: string;
  /** Query added to the run links of the answer. */
  runLinkQuery: string;
};

/** Opening (design.md §9.5), in ms since the drop started to land or to spread. */
const PLACED_WITHIN_PX = 10; // close enough to the landing point: it spreads...
const PLACING_MAX_MS = 800; // ...or after this long at the latest
const MORPH_JUMP_MS = 260; // hidden under the growing panel, the drop jumps to the panel's corner
const MORPH_OPEN_MS = 400; // the content fades in, the drop forms again (520 − 120)
/** Closing: the content fades out, then the panel folds, then the drop leaves (130 + 520 − 90). */
const CLOSE_FOLD_MS = 130;
const CLOSE_DONE_MS = 560;

/** Scroll (design.md §9.4). In its corner, the drop is dragged by 28 % of the scroll, ±46 px at most... */
const FLOAT_DRAG = 0.28;
const FLOAT_LIMIT = 46;
/** ...and pushed: 3 px/s of speed per px scrolled. Tied to the page, it follows 75 % of the scroll. */
const FLOAT_KICK = 3;
const PAGE_FOLLOW = 0.75;

/** The speed used for the stretch is smoothed at this rate, per second. */
const VELOCITY_SMOOTHING = 12;

/** Everything the loop reads and writes at each frame. In a ref: writing to it re-renders nothing. */
type Motion = {
  params: AeroParams; // current, interpolated parameters
  time: number; // seconds since the start
  wave: number; // phase of the ripples
  placed: boolean; // false until the first frame has put the drop in its corner
  x: SpringState; // travel springs: the drop towards its anchor, in screen px
  y: SpringState;
  float: SpringState; // floating spring: an offset on y, shaken by the scroll
  smoothed: Point; // smoothed speed, for the stretch
  // Inputs, written by the listeners:
  mouse: Point | null; // last position of the mouse; null: no mouse, or out of the window
  hovered: boolean; // the mouse is on the drop itself
  lastScroll: number; // window.scrollY at the last scroll event
  pageAnchored: boolean; // the anchor is in the page (title), not on the screen (corner)
  // What was asked since the last frame: a click on the drop; ×, Escape or a press
  // elsewhere; "Try again" in the error panel.
  request: "none" | "toggle" | "close" | "retry";
  resized: boolean; // the window was resized since the last frame
  // Scenario:
  phase: AeroPhase;
  phaseSince: number; // when the phase started, in ms (performance.now())
  phaseStepDone: boolean; // the step in the middle of the phase (jump, fold) is done
  // The target the drop is about: the watched one while idle (the last one watched when none
  // is), frozen from the click until the panel has folded. Its card gives way to the panel.
  focus: string | null;
  asking: string | null; // memory key of the last question asked
  spoken: string | null; // the "already spoken" rule: the target Aero last spoke about
  burst: number; // progress of the burst of an error, 0 to 1; 1: no burst
  retryAfterClose: boolean; // "Try again": ask again once the panel has folded
  shownStatus: AeroAnswer["status"] | null; // status of the answer in the panel
  disabled: AeroAnswer | null; // the "disabled" answer, once received: Aero is turned off
};

/** The answer shown when Aero failed, whatever the reason (the Server Action gives the same). */
const ERROR_ANSWER: AeroAnswer = { status: "error", headline: null, answer: null, cached: false };

/** Key of an answer in the memory: the place's key, prefixed by its target, so that two places never mix. */
function memoryKey(place: AeroPlace): string {
  return `${place.target}|${place.key}`;
}

/** The card of a target in the page, by its data attribute; null: not in the page. */
function findCard(target: string): Element | null {
  return document.querySelector(`[data-aero-target="${CSS.escape(target)}"]`);
}

/** The card gives way to the panel with this transition (design.md §9.5). */
const YIELD_TRANSITION = "margin-right 0.42s cubic-bezier(0.3, 0.9, 0.3, 1)";

/**
 * The card gives way to the panel: `room.width` px of right margin (the chart is drawn again
 * in the width left), and the block around the card keeps at least the height of the panel,
 * so that what follows in the page does not slide under it. null: the card takes its width back.
 * Written to the elements' style: React sets no style on them, so it never undoes this.
 */
function yieldRoom(card: Element | null, room: { width: number; height: number } | null, animated = true) {
  if (!(card instanceof HTMLElement)) {
    return;
  }
  const around = card.parentElement;
  const yielding = room !== null && room.width > 0;
  card.style.transition = animated ? YIELD_TRANSITION : "none";
  if (around !== null) {
    // The panel starts at the top of the card, which is lower than the top of the block (title).
    const above = card.getBoundingClientRect().top - around.getBoundingClientRect().top;
    around.style.minHeight = yielding ? `${above + room.height}px` : "";
  }
  card.style.marginRight = yielding ? `${room.width}px` : "";
}

/**
 * Measure and place the panel next to the card, which then gives way if needed. The panel
 * needs the card at full width: when it has already given way (`replace`: the window was
 * resized), it takes its width back first, without animation.
 */
function placePanel(panel: AeroPanelHandle, card: Element, replace: boolean) {
  if (replace) {
    yieldRoom(card, null, false);
  }
  const room = panel.place(card.getBoundingClientRect());
  yieldRoom(card, room, !replace);
}

/** Enter a phase: note when, for the steps that follow at fixed delays. */
function enterPhase(m: Motion, phase: AeroPhase) {
  m.phase = phase;
  m.phaseSince = performance.now();
  m.phaseStepDone = false;
}

/** Rest corner of the drop, in screen px (design.md §9.4): in the right margin, near the bottom. */
function restPoint(viewportWidth: number, viewportHeight: number, r0: number): Point {
  const margin = Math.max(20, (viewportWidth - 1000) / 2 + 20);
  const x =
    margin >= 70
      ? viewportWidth - margin + Math.min(margin / 2, 46)
      : viewportWidth - Math.max(0.6 * r0 + 3, margin / 2);
  return { x, y: viewportHeight - (viewportWidth < 640 ? 70 : 86) };
}

/** Point next to the card's title, in screen px: on its right, at mid-height. */
function titlePoint(title: DOMRect, r0: number): Point {
  return { x: title.right + r0 * 0.72 + 9, y: title.top + title.height / 2 };
}

type AeroLayerProps = {
  /** The places of the page, in the order of the page. One drop and one panel for all of them. */
  places: AeroPlace[];
};

/**
 * Aero on the page (design.md §9): owns the one animation loop, decides where the drop goes
 * and in which state, and tells the drop and the panel what to do. The drop rests in its
 * corner, rises next to the title of the watched card (one of the page's places), floats
 * with the scroll; on a click it asks for that place's text (its Server Action), thinks,
 * then spreads into the panel. Nothing is asked on load or on hover (design.md §9.6).
 */
export function AeroLayer({ places }: AeroLayerProps) {
  const blobRef = useRef<AeroBlobHandle>(null);
  const panelRef = useRef<AeroPanelHandle>(null);
  // The cards, by target, found in the page by their data attribute.
  const cards = useRef(new Map<string, Element>());
  // The places of the last render, for the loop (which is created once and would otherwise
  // keep those of the first render).
  const placesRef = useRef(places);
  // The content of the panel and the place the drop is about: React states, they change
  // rarely (once per click, once per card watched).
  const [result, setResult] = useState<AeroAnswer | null>(null);
  const [focus, setFocus] = useState<string | null>(places[0]?.target ?? null);
  // Memory of the answers, by place and key, for as long as the page lives: a second click
  // opens the panel without a call. A ref: nothing on screen depends on it.
  const memory = useRef(new Map<string, AeroAnswer>());
  const motion = useRef<Motion>({
    params: { ...AERO_STATES.rest, vis: 1, dull: 0 },
    time: 0,
    wave: 0,
    placed: false,
    x: { position: 0, velocity: 0 },
    y: { position: 0, velocity: 0 },
    float: { position: 0, velocity: 0 },
    smoothed: { x: 0, y: 0 },
    mouse: null,
    hovered: false,
    lastScroll: 0,
    pageAnchored: false,
    request: "none",
    resized: false,
    phase: "idle",
    phaseSince: 0,
    phaseStepDone: false,
    focus: places[0]?.target ?? null,
    asking: null,
    spoken: null,
    burst: 1,
    retryAfterClose: false,
    shownStatus: null,
    disabled: null,
  });

  /** The card of a target, looked for again if React replaced its element. */
  const cardOf = useCallback((target: string | null): Element | null => {
    if (target === null) {
      return null;
    }
    let card = cards.current.get(target) ?? null;
    if (card === null || !card.isConnected) {
      card = findCard(target);
      if (card !== null) {
        cards.current.set(target, card);
      }
    }
    return card;
  }, []);

  useEffect(() => {
    placesRef.current = places;
  });

  // The key of a place changed (the page was rendered again: another period, another filter,
  // a label changed): what Aero said or was about to say is about the old question. Close if
  // it was the place of the panel; the next click asks the new question.
  const keys = places.map(memoryKey).join("\n");
  useEffect(() => {
    const m = motion.current;
    const place = placesRef.current.find((p) => p.target === m.focus);
    if (place === undefined || m.asking === null || memoryKey(place) === m.asking) {
      return;
    }
    if (m.phase === "thinking" || m.phase === "burst") {
      enterPhase(m, "idle"); // the answer on its way will be kept in memory, not shown
      m.burst = 1;
    } else if (m.phase !== "idle") {
      m.request = "close";
    }
  }, [keys]);

  /**
   * Ask the question of the place the drop is about: from the memory if it is there,
   * otherwise through its Server Action, while the drop thinks. useCallback: the loop,
   * created once, calls it.
   */
  const ask = useCallback(() => {
    const m = motion.current;
    const place = placesRef.current.find((p) => p.target === m.focus);
    if (place === undefined) {
      return; // no place on the page: nothing to ask
    }
    const key = memoryKey(place);
    m.asking = key;
    m.spoken = null;
    enterPhase(m, "thinking");
    // Turned off: the same answer whatever the question. A copy: a new object, so that React
    // sees a change even when the same answer is shown twice in a row.
    const known = m.disabled ?? memory.current.get(key);
    if (known !== undefined) {
      setResult({ ...known });
      return;
    }
    // catch: the Server Action itself never throws, but the call to the Next server can
    // fail (network cut): an error like another, not a drop that thinks forever.
    const answering = place.ask().catch(() => ERROR_ANSWER);
    void answering.then((answer) => {
      if (answer.status === "disabled") {
        m.disabled = answer;
      }
      if (answer.status !== "error") {
        memory.current.set(key, answer); // an error is not kept: the next click asks again
      }
      // Still waiting for this very answer? (The question may have changed meanwhile.)
      if (m.phase !== "thinking" || m.asking !== key) {
        return;
      }
      if (answer.status === "error") {
        // The drop bursts first; the loop opens the error panel at the end of the burst.
        m.burst = 0;
        enterPhase(m, "burst");
      } else {
        setResult(answer);
      }
    });
  }, []);

  // Inputs: the listeners only note what happened; the loop decides what to do with it.
  useEffect(() => {
    const m = motion.current;
    m.lastScroll = window.scrollY;

    function handleScroll() {
      const dy = window.scrollY - m.lastScroll;
      m.lastScroll = window.scrollY;
      if (m.pageAnchored) {
        // Tied to the page: follow most of the scroll, the spring catches up the rest.
        m.y.position -= dy * PAGE_FOLLOW;
      } else {
        // In its corner: dragged along, then it falls back and oscillates a little.
        const dragged = m.float.position - dy * FLOAT_DRAG;
        m.float.position = Math.max(-FLOAT_LIMIT, Math.min(FLOAT_LIMIT, dragged));
        m.float.velocity -= dy * FLOAT_KICK;
      }
    }
    function handlePointerMove(event: PointerEvent) {
      if (event.pointerType === "mouse") {
        m.mouse = { x: event.clientX, y: event.clientY };
      }
    }
    function handleMouseLeave() {
      m.mouse = null; // the mouse left the window: it is on no card
    }
    // A press anywhere but on the panel or the drop closes the open panel.
    function handlePointerDown(event: PointerEvent) {
      const onAero = event.target instanceof Element && event.target.closest("[data-aero]") !== null;
      if (m.phase === "open" && !onAero) {
        m.request = "close";
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        m.request = "close";
      }
    }
    function handleResize() {
      m.resized = true;
    }

    // passive: these listeners never block the scroll (they cannot call preventDefault).
    window.addEventListener("scroll", handleScroll, { passive: true });
    window.addEventListener("resize", handleResize);
    document.addEventListener("pointermove", handlePointerMove, { passive: true });
    // true (capture): heard before the element pressed, even if it stops the event.
    document.addEventListener("pointerdown", handlePointerDown, true);
    document.addEventListener("keydown", handleKeyDown);
    document.documentElement.addEventListener("mouseleave", handleMouseLeave);
    return () => {
      window.removeEventListener("scroll", handleScroll);
      window.removeEventListener("resize", handleResize);
      document.removeEventListener("pointermove", handlePointerMove);
      document.removeEventListener("pointerdown", handlePointerDown, true);
      document.removeEventListener("keydown", handleKeyDown);
      document.documentElement.removeEventListener("mouseleave", handleMouseLeave);
      yieldRoom(cardOf(m.focus), null, false); // Aero goes away: the card takes its width back
    };
  }, [cardOf]);

  // The answer has arrived and React has rendered it in the (hidden) panel: measure the
  // panel, choose its place, and send the drop to land there. The loop does the rest.
  useEffect(() => {
    const m = motion.current;
    m.shownStatus = result?.status ?? null;
    if (result === null || (m.phase !== "thinking" && m.phase !== "burst")) {
      return;
    }
    const card = cardOf(m.focus);
    if (card === null || panelRef.current === null) {
      enterPhase(m, "idle"); // no card to open next to: back to rest
      return;
    }
    placePanel(panelRef.current, card, false);
    enterPhase(m, "placing");
  }, [result, cardOf]);

  // useCallback: the same function at every render, so the loop is started once.
  const frame = useCallback((dt: number) => {
    const m = motion.current;
    const panel = panelRef.current;
    const width = window.innerWidth;
    const height = window.innerHeight;
    const r0 = baseRadius(width, height);

    // ── Which card is watched (domain/aero-states.ts), among all the places of the page ──
    const targets = placesRef.current.map((place) => place.target);
    const boxes = targets.map((target) => cardOf(target)?.getBoundingClientRect() ?? null);
    const touch = window.matchMedia("(hover: none)").matches || width < 640;
    const watchedIndex = watchedTarget(boxes, m.mouse, touch, height);
    const watched = watchedIndex === null ? null : targets[watchedIndex];
    // At rest, the drop is about the watched card. From the click until the panel has
    // folded, it stays on its card: another card watched changes nothing.
    if (m.phase === "idle" && watched !== null && watched !== m.focus) {
      m.focus = watched;
      setFocus(watched); // rare: only when another card is watched
    }
    const focusCard = cardOf(m.focus);
    const title = focusCard?.querySelector("[data-aero-title]")?.getBoundingClientRect();

    // ── Scenario: what was asked since the last frame, then the steps at fixed delays ──
    /** Drop everything at once: the panel disappears, the drop is free again. */
    const reset = (spoken: boolean) => {
      panel?.hide();
      yieldRoom(focusCard, null);
      enterPhase(m, "idle");
      m.spoken = spoken ? m.focus : null;
      m.retryAfterClose = false;
      setResult(null);
    };
    const inTransition = m.phase === "placing" || m.phase === "morphing" || m.phase === "closing";
    if (m.resized) {
      m.resized = false;
      if (m.phase === "open" && focusCard !== null && panel !== null) {
        placePanel(panel, focusCard, true); // new place, taken at once
        panel.settle();
      } else if (inTransition) {
        reset(false);
      }
    }
    const request = m.request;
    m.request = "none";
    if (m.phase === "open" && request !== "none") {
      // ×, Escape, a press elsewhere, a click on the drop or "Try again": the content
      // fades out first.
      panel?.showContent(false);
      enterPhase(m, "closing");
      m.retryAfterClose = request === "retry";
    } else if (request === "close" && (m.phase === "placing" || m.phase === "morphing")) {
      reset(true);
    } else if (request === "toggle" && m.phase === "idle") {
      ask(); // a click on the drop at rest: the only moment Aero's text is asked for
    }

    // Burst of an error: 1.2 s, then the error panel opens (through the effect on `result`).
    if (m.burst < 1) {
      m.burst = Math.min(1, m.burst + dt / BURST_SECONDS);
      if (m.burst >= 1 && m.phase === "burst") {
        setResult({ ...ERROR_ANSWER });
      }
    }

    const elapsed = performance.now() - m.phaseSince;
    if (m.phase === "morphing") {
      if (!m.phaseStepDone && elapsed >= MORPH_JUMP_MS && panel !== null) {
        // Not drawn (vis 0) under the growing panel, the drop jumps to the panel's corner.
        m.phaseStepDone = true;
        const { hold } = panel.anchors();
        m.x = { position: hold.x, velocity: 0 };
        m.y = { position: hold.y, velocity: 0 };
        m.float = { position: 0, velocity: 0 };
      }
      if (elapsed >= MORPH_OPEN_MS) {
        panel?.showContent(true);
        enterPhase(m, "open"); // the drop forms again, small, at the corner
      }
    } else if (m.phase === "closing") {
      if (!m.phaseStepDone && elapsed >= CLOSE_FOLD_MS && panel !== null) {
        m.phaseStepDone = true;
        const { hold } = panel.anchors();
        m.x = { position: hold.x, velocity: 0 };
        m.y = { position: hold.y, velocity: 0 };
        panel.fold();
        yieldRoom(focusCard, null); // the card takes its width back while the panel folds
      }
      if (elapsed >= CLOSE_DONE_MS) {
        const retry = m.retryAfterClose;
        reset(true); // it does not rise again while the card is still watched
        if (retry) {
          ask(); // "Try again": the panel has folded, Aero thinks again
        }
      }
    }

    // ── Situation -> state -> parameters (domain/aero-states.ts) ──
    m.spoken = staysSpoken(m.spoken, watched);
    const disabled = m.disabled !== null;
    // Attentive only for the card the drop is about (the watched one, at rest).
    const state = targetState(m.phase, watched !== null && watched === m.focus, m.spoken !== null, disabled);
    const target = targetParams(state, m.phase, m.hovered, {
      disabled,
      errorShown: m.phase === "open" && m.shownStatus === "error",
    });
    m.params = approachParams(m.params, target, dt);

    // ── Anchor: where the drop is tied, and with which spring ──
    const corner = restPoint(width, height, r0);
    const { place, spring } = anchorFor(m.phase, state);
    const panelAnchors = (place === "spread" || place === "panel") && panel !== null ? panel.anchors() : null;
    let anchor = corner;
    if (panelAnchors !== null) {
      anchor = place === "spread" ? panelAnchors.spread : panelAnchors.hold;
    } else if (place === "title" && title !== undefined) {
      anchor = titlePoint(title, r0);
    }
    // In the page (title, panel): it scrolls with it. On the screen (corner, sheet): it floats.
    m.pageAnchored = panelAnchors !== null ? !panelAnchors.sheet : place === "title";
    if (m.params.jit > 0.01) {
      const jitter = jitterOffset(m.time, m.params.jit);
      anchor = { x: anchor.x + jitter.x, y: anchor.y + jitter.y };
    }
    if (!m.placed) {
      // First frame: the drop starts in its corner, it does not fly in from (0, 0).
      m.placed = true;
      m.x.position = corner.x;
      m.y.position = corner.y;
    }

    // ── Springs, then the smoothed speed (the stretch must not flicker with each frame) ──
    m.x = stepSpring(m.x, anchor.x, spring, dt);
    m.y = stepSpring(m.y, anchor.y, spring, dt);
    m.float = stepSpring(m.float, 0, FLOAT_SPRING, dt);
    const share = 1 - Math.exp(-VELOCITY_SMOOTHING * dt);
    m.smoothed.x += (m.x.velocity - m.smoothed.x) * share;
    m.smoothed.y += (m.y.velocity + m.float.velocity - m.smoothed.y) * share;
    const distance = Math.hypot(m.x.position - anchor.x, m.y.position - anchor.y);

    // Landed (or long enough): the drop spreads and becomes the panel.
    if (m.phase === "placing" && (distance < PLACED_WITHIN_PX || elapsed > PLACING_MAX_MS)) {
      const radius = Math.max(6, r0 * m.params.size);
      panel?.spread({ x: m.x.position, y: m.y.position + m.float.position }, radius);
      m.params = { ...m.params, vis: 0 }; // at once: the panel takes its place
      enterPhase(m, "morphing");
    }

    m.time += dt;
    m.wave = advancePhase(m.wave, m.params.speed, dt);

    blobRef.current?.draw({
      x: m.x.position,
      y: m.y.position + m.float.position,
      r0,
      params: m.params,
      time: m.time,
      phase: m.wave,
      velocity: m.smoothed,
      burst: m.burst,
    });

    // Calm (one frame out of three is enough): at rest in the corner, nothing moving, no
    // transition under way. Only the breathing shows.
    const moving =
      Math.hypot(m.x.velocity, m.y.velocity) > 2 ||
      Math.abs(m.float.velocity) > 2 ||
      Math.abs(m.float.position) > 0.3 ||
      distance > 0.6;
    return (
      state === "rest" &&
      !m.hovered &&
      m.phase === "idle" &&
      m.burst >= 1 &&
      !moving &&
      Math.abs(m.params.size - target.size) < 0.004 &&
      Math.abs(m.params.op - target.op) < 0.004
    );
  }, [ask, cardOf]);
  useAnimationLoop(frame);

  // What the drop and the panel show: those of the place the drop is about.
  const shown = places.find((place) => place.target === focus);

  return (
    <>
      <AeroPanel
        ref={panelRef}
        result={result}
        subject={shown?.subject ?? ""}
        runLinkQuery={shown?.runLinkQuery ?? ""}
        onClose={() => {
          motion.current.request = "close";
        }}
        onRetry={() => {
          motion.current.request = "retry";
        }}
      />
      <AeroBlob
        ref={blobRef}
        label={shown?.label ?? ""}
        onClick={() => {
          motion.current.request = "toggle";
        }}
        onHoverChange={(hovered) => {
          motion.current.hovered = hovered;
        }}
      />
    </>
  );
}
