// Which item of a group shows its extra content (design.md §7.1: the analysis cards).
// The same reveal for the three ways of pointing at an item:
// - mouse: shown while the pointer is over the item;
// - touch or pen: a tap shows it, a second tap on the same item hides it;
// - keyboard: shown while the item has the focus.
// Reusable: items are named by any string id; the hook knows nothing about runs.

import { useState, type FocusEvent, type PointerEvent } from "react";

/** Event handlers to spread on an item: `<div {...reveal.handlersFor("ef")}>`. */
export type RevealHandlers = {
  onPointerEnter: (event: PointerEvent) => void;
  onPointerLeave: (event: PointerEvent) => void;
  onPointerDown: (event: PointerEvent) => void;
  onFocus: (event: FocusEvent) => void;
  onBlur: (event: FocusEvent) => void;
};

export type Reveal<Id extends string> = {
  /** The item currently shown, or null. */
  revealed: Id | null;
  handlersFor: (id: Id) => RevealHandlers;
};

export function useRevealOnHover<Id extends string>(): Reveal<Id> {
  const [revealed, setRevealed] = useState<Id | null>(null);

  const handlersFor = (id: Id): RevealHandlers => ({
    // A tap also fires enter and leave (touch pointers "enter" on contact): mouse only here,
    // touch is handled by onPointerDown.
    onPointerEnter: (event) => {
      if (event.pointerType === "mouse") setRevealed(id);
    },
    onPointerLeave: (event) => {
      if (event.pointerType === "mouse") setRevealed(null);
    },
    // Toggle: a second tap on the shown item hides it. The functional update reads the
    // current value, not the one of the last render.
    onPointerDown: (event) => {
      if (event.pointerType !== "mouse") {
        setRevealed((current) => (current === id ? null : id));
      }
    },
    // Focus comes from the keyboard (Tab) or from a tap/click on the item: in both cases,
    // show it. Tapping elsewhere moves the focus away, which hides it.
    onFocus: () => setRevealed(id),
    onBlur: () => setRevealed(null),
  });

  return { revealed, handlersFor };
}
