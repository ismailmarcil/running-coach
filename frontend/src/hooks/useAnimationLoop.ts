// One animation loop (design.md §9.7): calls a function before each repaint of the screen,
// with the time elapsed since the previous call. Reusable: knows nothing about Aero.
// - calm mode: when the function says nothing is moving, only one frame out of three is run;
// - the loop stops while the tab is hidden, and for good when the component goes away.

import { useEffect } from "react";

/** Elapsed time passed to the function, in seconds, kept within these bounds. */
const MIN_DT = 0.001;
const MAX_DT = 0.05; // after a long pause (slow frame, tab switch), no huge jump

/**
 * `useAnimationLoop(onFrame)`: `onFrame(dt)` runs at each frame, dt in seconds. It returns
 * true when the scene is calm (nothing moves, no transition under way): the loop then runs
 * it on one frame out of three only (about 20 per second on a 60 Hz screen).
 *
 * `onFrame` must not update a React state at each frame (60 renders per second): it writes
 * to the DOM through refs.
 */
export function useAnimationLoop(onFrame: (dt: number) => boolean): void {
  useEffect(() => {
    let request = 0; // id of the frame asked for; 0: the loop is stopped
    let last = 0; // time of the previous frame run, in ms
    let skipped = 0;
    let calm = false;

    function frame(now: number) {
      request = requestAnimationFrame(frame); // ask for the next frame right away
      if (calm) {
        skipped += 1;
        if (skipped % 3 !== 0) {
          return;
        }
      }
      const dt = Math.max(MIN_DT, Math.min(MAX_DT, (now - last) / 1000));
      last = now;
      calm = onFrame(dt);
    }

    function play() {
      if (request === 0 && !document.hidden) {
        last = performance.now();
        request = requestAnimationFrame(frame);
      }
    }

    function pause() {
      cancelAnimationFrame(request);
      request = 0;
    }

    function handleVisibility() {
      if (document.hidden) {
        pause();
      } else {
        play();
      }
    }

    document.addEventListener("visibilitychange", handleVisibility);
    play();
    // Cleanup: when the component goes away (or before the effect runs again with a new
    // onFrame), stop the loop and remove the listener. Without it, the loop would go on
    // forever, writing to elements that no longer exist.
    return () => {
      pause();
      document.removeEventListener("visibilitychange", handleVisibility);
    };
  }, [onFrame]);
}
