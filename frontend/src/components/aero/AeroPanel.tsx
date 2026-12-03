"use client"; // client component: it measures itself and animates in the browser

import Link from "next/link";
import { useImperativeHandle, useRef, type Ref } from "react";

import { parseAnswer } from "@/domain/aero-answer";
import type { Point } from "@/domain/aero-shape";
import { activityHref } from "@/domain/query-string";
import { useT } from "@/hooks/useT";
import type { AeroAnswer } from "@/lib/api/types";

/** design.md §9.5: width of the panel, gap to the card, margin kept to the edge of the screen. */
const WIDTH = 320;
const GAP = 10;
const EDGE = 16;
/** Under this width of screen, or of card (panel + gap + 420 px of chart left), a bottom sheet. */
const SHEET_BELOW = 640;
const MIN_CARD_WIDTH = WIDTH + GAP + 420;
/** A bottom sheet takes at most this share of the screen's height. */
const SHEET_MAX_HEIGHT = 0.74;
/** Radius of the drop the panel folds back into, in px. */
const FOLDED_RADIUS = 9;

/**
 * The spreading: the box grows to the panel's size in 520 ms with a slight bounce, its
 * corners follow, and its colour goes from the accent to the card's.
 */
const BOUNCE = "0.52s cubic-bezier(0.3, 1.22, 0.4, 1)";
const TRANSITION = [
  `left ${BOUNCE}`,
  `top ${BOUNCE}`,
  `width ${BOUNCE}`,
  `height ${BOUNCE}`,
  "border-radius 0.52s ease",
  "background-color 0.38s ease",
  "border-color 0.38s ease",
].join(", ");

/** A box: left and top relative to the panel's positioned ancestor (to the screen for a sheet). */
type Box = { left: number; top: number; width: number; height: number };

/** What AeroLayer can ask of the panel, through its ref. All of it without any re-render. */
export type AeroPanelHandle = {
  /**
   * Measure the content and choose the place, next to `card` (its rectangle at full width).
   * Nothing is shown yet. Returns the room the card must give way: `width` px on its right
   * (0: the panel fits in the margin, or is a sheet), and the height of the panel.
   */
  place: (card: DOMRect) => { width: number; height: number };
  /** Spread from a drop (centre in screen px, radius) to the panel's place. */
  spread: (from: Point, radius: number) => void;
  /** Go to the panel's place at once, without animation (the window was resized). */
  settle: () => void;
  /** Fade the content in or out. */
  showContent: (shown: boolean) => void;
  /** Fold back into a drop, at the corner where the drop sits. */
  fold: () => void;
  hide: () => void;
  /** Where the drop sits while the panel is open, and where it lands before spreading (screen px). */
  anchors: () => { hold: Point; spread: Point; sheet: boolean };
};

type AeroPanelProps = {
  ref: Ref<AeroPanelHandle>;
  /** The answer to show; null: no content (the panel is hidden). */
  result: AeroAnswer | null;
  /** What is analysed, already translated: "Aerobic efficiency (EF) · 12W". */
  subject: string;
  /** Query of the run links (period, filter and back=progress). */
  runLinkQuery: string;
  onClose: () => void;
  /** "Try again", in the error panel. */
  onRetry: () => void;
};

/**
 * Aero's panel (design.md §9.5, variant A): a card of 320 px next to the EF card (in the
 * margin, or in the column, where the card gives way to it), or a bottom sheet on a narrow screen. React renders its content; its place
 * and its animations are written directly to the element, by the methods of its handle.
 */
export function AeroPanel({ ref, result, subject, runLinkQuery, onClose, onRetry }: AeroPanelProps) {
  const t = useT();
  const rootRef = useRef<HTMLDivElement>(null);
  const innerRef = useRef<HTMLDivElement>(null);
  // The place chosen by place(), kept for the other methods.
  const placed = useRef<{ box: Box; sheet: boolean }>({ box: { left: 0, top: 0, width: 0, height: 0 }, sheet: false });

  useImperativeHandle(ref, () => {
    /** Screen position of what the box is relative to: the positioned ancestor, or the screen. */
    function origin(root: HTMLElement): Point {
      if (placed.current.sheet || root.offsetParent === null) {
        return { x: 0, y: 0 };
      }
      const rect = root.offsetParent.getBoundingClientRect();
      return { x: rect.left, y: rect.top };
    }
    function setBox(root: HTMLElement, box: Box, radius: string) {
      root.style.left = `${box.left}px`;
      root.style.top = `${box.top}px`;
      root.style.width = `${box.width}px`;
      root.style.height = `${box.height}px`;
      root.style.borderRadius = radius; // "": the radius of the classes
    }
    /** Look of a drop (accent, no shadow) or of a card (the classes). */
    function setDropLook(root: HTMLElement, drop: boolean) {
      root.style.backgroundColor = drop ? "var(--accent)" : "";
      root.style.borderColor = drop ? "var(--accent)" : "";
      root.style.boxShadow = drop ? "none" : "";
    }
    /** Screen position of the top left corner of the placed panel. */
    function corner(root: HTMLElement): Point {
      const o = origin(root);
      return { x: o.x + placed.current.box.left, y: o.y + placed.current.box.top };
    }

    return {
      place(card) {
        const root = rootRef.current;
        const inner = innerRef.current;
        if (root === null || inner === null) {
          return { width: 0, height: 0 };
        }
        const viewportWidth = window.innerWidth;
        const viewportHeight = window.innerHeight;
        const sheet = viewportWidth < SHEET_BELOW || card.width < MIN_CARD_WIDTH;

        // In the page but invisible, so that the content can be measured.
        root.removeAttribute("style");
        root.style.display = "block";
        root.style.visibility = "hidden";
        root.style.transition = "none";
        root.style.position = sheet ? "fixed" : "absolute";
        root.toggleAttribute("data-sheet", sheet);
        inner.style.maxHeight = "";

        if (sheet) {
          // Full width, stuck to the bottom; the content scrolls if it is too tall.
          inner.style.width = `${viewportWidth}px`;
          const height = Math.min(inner.offsetHeight, Math.round(viewportHeight * SHEET_MAX_HEIGHT));
          inner.style.maxHeight = `${height}px`;
          placed.current = { sheet, box: { left: 0, top: viewportHeight - height, width: viewportWidth, height } };
          return { width: 0, height };
        }
        // The content has a fixed width (320 − the two 0.5 px borders): its lines do not
        // move while the box grows around it. offsetHeight: its height in the page.
        inner.style.width = `${WIDTH - 1}px`;
        const height = inner.offsetHeight + 1;
        placed.current = { sheet, box: { left: 0, top: 0, width: WIDTH, height } }; // for origin()
        const o = origin(root);
        // Enough margin: outside the column, 10 px from the card. Otherwise in the column,
        // against the old right edge of the card, which gives way: 320 px and the 10 px gap.
        // Either way, aligned on the top of the card.
        const outside = viewportWidth - card.right >= WIDTH + GAP + EDGE;
        const left = (outside ? card.right + GAP : card.right - WIDTH) - o.x;
        placed.current.box = { left, top: card.top - o.y, width: WIDTH, height };
        return { width: outside ? 0 : WIDTH + GAP, height };
      },

      spread(from, radius) {
        const root = rootRef.current;
        if (root === null) {
          return;
        }
        const o = origin(root);
        // Start: a round box exactly on the drop, of its colour, without animation...
        setBox(
          root,
          { left: from.x - o.x - radius, top: from.y - o.y - radius, width: 2 * radius, height: 2 * radius },
          `${radius}px`,
        );
        setDropLook(root, true);
        root.style.visibility = "visible";
        // ...which the browser must take into account before the end values are written:
        // reading a size forces it to. Without this line, it would only see the end values
        // and nothing would animate.
        void root.offsetWidth;
        // End: the panel's place and look; the transitions do the rest.
        root.style.transition = TRANSITION;
        setDropLook(root, false);
        setBox(root, placed.current.box, "");
      },

      settle() {
        const root = rootRef.current;
        if (root === null) {
          return;
        }
        setBox(root, placed.current.box, "");
        root.style.visibility = "visible";
        root.setAttribute("data-shown", "");
        void root.offsetWidth; // same reason as in spread(): no animation towards this place
        root.style.transition = TRANSITION;
      },

      showContent(shown) {
        rootRef.current?.toggleAttribute("data-shown", shown);
      },

      fold() {
        const root = rootRef.current;
        if (root === null) {
          return;
        }
        const { box, sheet } = placed.current;
        const r = FOLDED_RADIUS;
        // Centred on the point where the drop sits (see anchors()).
        const centre = sheet ? { x: box.left + 26, y: box.top + 1 } : { x: box.left + 5, y: box.top + 5 };
        setDropLook(root, true);
        setBox(root, { left: centre.x - r, top: centre.y - r, width: 2 * r, height: 2 * r }, `${r}px`);
      },

      hide() {
        const root = rootRef.current;
        root?.removeAttribute("style"); // back to the classes: display none
        root?.removeAttribute("data-shown");
      },

      anchors() {
        const root = rootRef.current;
        const sheet = placed.current.sheet;
        if (root === null) {
          return { hold: { x: 0, y: 0 }, spread: { x: 0, y: 0 }, sheet };
        }
        const c = corner(root);
        return sheet
          ? {
              sheet,
              hold: { x: c.x + 26, y: c.y + 1 }, // above the left edge of the sheet
              spread: { x: window.innerWidth / 2, y: window.innerHeight - 80 },
            }
          : { sheet, hold: { x: c.x + 5, y: c.y + 5 }, spread: { x: c.x + 46, y: c.y + 46 } };
      },
    };
  });

  return (
    <div
      ref={rootRef}
      role="dialog"
      aria-label={t("aero.name")}
      data-aero // a press on it is not "elsewhere" (AeroLayer)
      // hidden until place(); group: the children read data-sheet and data-shown.
      // z-30: above the chart's tooltip and menus; z-40 as a sheet; the drop is above both.
      className="group z-30 hidden overflow-hidden rounded-xl border-[0.5px] border-line bg-card shadow-card data-sheet:z-40 data-sheet:rounded-t-2xl data-sheet:rounded-b-none data-sheet:border-b-0"
    >
      <div
        ref={innerRef}
        className="p-3.5 opacity-0 transition-opacity duration-200 group-data-shown:opacity-100 group-data-sheet:overflow-y-auto group-data-sheet:pb-[22px]"
      >
        {/* pl-4: room for the drop, which sits at the top left corner (34 px on a sheet). */}
        <div className="mb-2.5 flex items-baseline gap-1.5 pl-4 text-xs text-secondary group-data-sheet:pl-[34px]">
          <b className="font-medium text-text">{t("aero.name")}</b>
          <span>{subject}</span>
          <button
            type="button"
            aria-label={t("aero.close")}
            onClick={onClose}
            className="ml-auto size-[22px] cursor-pointer self-center rounded-md text-[15px] leading-none text-secondary hover:bg-accent-soft hover:text-text"
          >
            {t("aero.closeButton")}
          </button>
        </div>
        {result !== null && <PanelBody result={result} runLinkQuery={runLinkQuery} onRetry={onRetry} />}
      </div>
    </div>
  );
}

type PanelBodyProps = {
  result: AeroAnswer;
  runLinkQuery: string;
  onRetry: () => void;
};

/** The content under the header, by status (design.md §9.5). The status is a code of the API. */
function PanelBody({ result, runLinkQuery, onRetry }: PanelBodyProps) {
  const t = useT();
  const headline = "mb-2 text-sm leading-[1.4] font-medium";
  const answer = "text-[13px] leading-[1.6]";

  if (result.status === "not_enough_data") {
    return <p className={answer}>{t("aero.notEnoughData")}</p>;
  }
  if (result.status === "error") {
    return (
      <>
        <p className={answer}>{t("aero.error")}</p>
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 cursor-pointer rounded-lg border-[0.5px] border-line bg-page px-[11px] py-[5px] text-xs font-medium hover:border-accent hover:text-accent"
        >
          {t("aero.retry")}
        </button>
      </>
    );
  }
  if (result.status === "disabled") {
    return (
      <>
        <p className={headline}>{t("aero.disabled.title")}</p>
        <p className={answer}>{t("aero.disabled.text")}</p>
      </>
    );
  }
  // "ok": the API gives the headline and the answer with this status only.
  return (
    <>
      <p className={headline}>{result.headline}</p>
      <p className={answer}>
        {parseAnswer(result.answer ?? "").map((segment, index) =>
          segment.kind === "run" ? (
            // The date of a run opens it; its "←" link brings back here, in the same state.
            <Link
              key={index}
              href={activityHref(segment.runId, runLinkQuery)}
              className="text-accent underline decoration-[0.5px] underline-offset-[3px]"
            >
              {segment.text}
            </Link>
          ) : (
            <span key={index}>{segment.text}</span>
          ),
        )}
      </p>
    </>
  );
}
