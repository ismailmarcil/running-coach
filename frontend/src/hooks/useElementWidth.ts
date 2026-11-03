// Width of an element in px, kept up to date when it is resized (window, rotation...).
// For charts drawn in real pixels (laps chart: 24 px minimum per lap, horizontal scroll).

import { useEffect, useRef, useState } from "react";

/**
 * `const { ref, width } = useElementWidth<HTMLDivElement>(); <div ref={ref}>`.
 * `width` is null until the browser has measured the element (and on the server).
 */
export function useElementWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState<number | null>(null);

  useEffect(() => {
    const element = ref.current;
    if (element === null) {
      return;
    }
    // Called once right away, then on every size change of the element.
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(element);
    return () => observer.disconnect(); // cleanup when the component goes away
  }, []);

  return { ref, width };
}
