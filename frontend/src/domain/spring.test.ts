import { describe, expect, it } from "vitest";

import { type SpringState, type SpringTuning, stepSpring } from "@/domain/spring";

const AT_REST: SpringState = { position: 0, velocity: 0 };

/** Every state of a spring run for `seconds`, in frames of `dt`. */
function run(start: SpringState, target: number, tuning: SpringTuning, dt: number, seconds: number) {
  const states = [start];
  for (let time = 0; time < seconds; time += dt) {
    states.push(stepSpring(states[states.length - 1], target, tuning, dt));
  }
  return states;
}

describe("stepSpring", () => {
  it("does not move a spring already at its target", () => {
    expect(stepSpring({ position: 5, velocity: 0 }, 5, { stiffness: 20, dampingRatio: 1 }, 0.016)).toEqual({
      position: 5,
      velocity: 0,
    });
  });

  it("starts towards the target", () => {
    const next = stepSpring(AT_REST, 100, { stiffness: 20, dampingRatio: 1 }, 0.016);
    expect(next.position).toBeGreaterThan(0);
    expect(next.velocity).toBeGreaterThan(0);
  });

  it("comes back to the anchor and stops there", () => {
    const states = run({ position: 300, velocity: -200 }, 100, { stiffness: 12, dampingRatio: 1 }, 0.016, 5);
    const last = states[states.length - 1];
    expect(last.position).toBeCloseTo(100, 2);
    expect(last.velocity).toBeCloseTo(0, 2);
  });

  it("does not overshoot at damping ratio 1", () => {
    const states = run(AT_REST, 100, { stiffness: 20, dampingRatio: 1 }, 0.016, 5);
    expect(Math.max(...states.map((state) => state.position))).toBeLessThanOrEqual(100);
  });

  it("overshoots a little below damping ratio 1, then settles", () => {
    const states = run(AT_REST, 100, { stiffness: 75, dampingRatio: 0.62 }, 0.016, 4);
    const highest = Math.max(...states.map((state) => state.position));
    expect(highest).toBeGreaterThan(100);
    expect(highest).toBeLessThan(115);
    expect(states[states.length - 1].position).toBeCloseTo(100, 2);
  });

  it("does not blow up with frames of 50 ms, even for the stiffest spring", () => {
    // 50 ms: the longest dt the animation loop passes (a slow frame, or the calm mode).
    const states = run(AT_REST, 100, { stiffness: 130, dampingRatio: 0.78 }, 0.05, 5);
    for (const state of states) {
      expect(Math.abs(state.position)).toBeLessThan(200);
    }
    expect(states[states.length - 1].position).toBeCloseTo(100, 2);
  });

  it("leaves its input untouched", () => {
    const state = { position: 0, velocity: 0 };
    stepSpring(state, 100, { stiffness: 20, dampingRatio: 1 }, 0.016);
    expect(state).toEqual({ position: 0, velocity: 0 });
  });
});
