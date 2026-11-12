// Close a floating menu when the user clicks or taps anywhere else in the page
// (design.md §5). Reusable: knows nothing about menus, only "inside" and "outside" an element.

import { useEffect, useRef, type RefObject } from "react";

/**
 * Returns a ref to put on the element that counts as "inside" (the menu and its opening link).
 * While `active` is true, a press anywhere outside that element calls `onOutside`.
 */
export function useClickOutside<T extends HTMLElement>(
  active: boolean,
  onOutside: () => void,
): RefObject<T | null> {
  const ref = useRef<T>(null);

  useEffect(() => {
    if (!active) {
      return; // closed menu: no listener at all
    }
    // pointerdown, not click: covers mouse, touch and pen, and fires before the click
    // handlers of the page, so the menu is already closing when the target reacts.
    function handlePointerDown(event: PointerEvent) {
      if (ref.current !== null && !ref.current.contains(event.target as Node)) {
        onOutside();
      }
    }
    document.addEventListener("pointerdown", handlePointerDown);
    // Cleanup: React calls it when the menu closes, when the component goes away, or before
    // running the effect again; without it, every opening would add one more listener.
    return () => document.removeEventListener("pointerdown", handlePointerDown);
  }, [active, onOutside]);

  return ref;
}
