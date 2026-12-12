/**
 * Frame-based motion utilities. Every value derives from a frame number, so renders
 * are deterministic. Pure: no React or Remotion imports.
 */

export type Easing = (t: number) => number;

export const clamp = (value: number, lo = 0, hi = 1): number => Math.min(hi, Math.max(lo, value));
export const mix = (a: number, b: number, t: number): number => a + (b - a) * t;

export const easings = {
  linear: (t: number) => clamp(t),
  /** Cubic ease-in-out: the channel's default for purposeful moves. */
  inOutCubic: (t: number) => {
    const x = clamp(t);
    return x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2;
  },
  outCubic: (t: number) => 1 - (1 - clamp(t)) ** 3,
  inCubic: (t: number) => clamp(t) ** 3,
  outQuad: (t: number) => 1 - (1 - clamp(t)) ** 2,
  inOutSine: (t: number) => -(Math.cos(Math.PI * clamp(t)) - 1) / 2,
  /** Slight overshoot (settles at 1): for elements that pop into place. */
  outBack: (t: number) => {
    const x = clamp(t);
    const c1 = 1.70158;
    const c3 = c1 + 1;
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2;
  },
} satisfies Record<string, Easing>;

/** 0 at or before `start`, 1 at or after `end`, eased in between. */
export function progress(frame: number, start: number, end: number, easing: Easing = easings.linear): number {
  if (end <= start) return frame >= end ? 1 : 0;
  return easing(clamp((frame - start) / (end - start)));
}

/** Progress of the index-th item in a staggered sequence. */
export function stagger(
  frame: number, start: number, index: number, gap: number, duration: number, easing: Easing = easings.outCubic,
): number {
  const begin = start + index * gap;
  return progress(frame, begin, begin + duration, easing);
}

/** Rises 0→1 over [inStart, inEnd] and falls back to 0 over [outStart, outEnd]. */
export function envelope(frame: number, inStart: number, inEnd: number, outStart: number, outEnd: number): number {
  return Math.min(progress(frame, inStart, inEnd, easings.outCubic), 1 - progress(frame, outStart, outEnd, easings.inCubic));
}

/** Deterministic oscillation in [-1, 1] with a period in frames. */
export const wave = (frame: number, period: number, phase = 0): number =>
  Math.sin(((frame + phase) / period) * Math.PI * 2);
