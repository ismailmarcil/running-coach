// One step of a damped spring (design.md §9.4): a value pulled towards a target, which
// arrives with some inertia instead of jumping there. Generic: one dimension, no unit;
// a point on the screen uses two springs (x and y). Pure: no React, no DOM.

export type SpringState = { position: number; velocity: number };

/** How a spring behaves. */
export type SpringTuning = {
  stiffness: number; // k: how hard the spring pulls (higher: faster)
  /** Z: 1 arrives as fast as possible without overshoot; below 1, it overshoots and oscillates. */
  dampingRatio: number;
};

/** Sub-steps per frame: two half-steps are steadier than one full step, for a stiff spring. */
const SUB_STEPS = 2;

/**
 * The spring `dt` seconds later. Acceleration = k × (target − position) − c × velocity,
 * with the damping c = 2 √k × Z. Semi-implicit Euler: the velocity is updated first, and
 * the position then moves with the NEW velocity, which keeps the spring stable where the
 * plain method (old velocity) gains energy and blows up.
 * Returns a new state; `state` is left untouched.
 */
export function stepSpring(
  state: SpringState,
  target: number,
  { stiffness, dampingRatio }: SpringTuning,
  dt: number,
): SpringState {
  const damping = 2 * Math.sqrt(stiffness) * dampingRatio;
  const h = dt / SUB_STEPS;
  let { position, velocity } = state;
  for (let i = 0; i < SUB_STEPS; i++) {
    velocity += (stiffness * (target - position) - damping * velocity) * h;
    position += velocity * h;
  }
  return { position, velocity };
}
