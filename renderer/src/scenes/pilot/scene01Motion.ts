/** Deterministic nozzle choreography for scene 01 (pure: no React/Remotion imports). */
import { easings } from "../../motion/easing";
import { type Point, lerpPoint as lerp, quadPoint } from "../../motion/geometry";

export type { Point };

export const BED = { left: 230, right: 850, top: 1110, height: 26 } as const;
export const START: Point = { x: 540, y: 860 };
export const TARGET_A: Point = { x: 330, y: 960 };
export const TARGET_B: Point = { x: 760, y: 1030 };
const ARC_CONTROL: Point = { x: 560, y: 820 };
/** Illustrative candidate positions only; they carry no factual meaning. */
export const CANDIDATES: readonly Point[] = [
  TARGET_A, { x: 455, y: 905 }, { x: 640, y: 950 }, { x: 815, y: 915 }, { x: 270, y: 1050 }, TARGET_B,
];

export const TIMING = {
  moveToA: [14, 40],
  moveToB: [46, 80],
  trailFrames: 22,
} as const;

/** Smooth ease-in-out (cubic), used for every move. */
export const ease = easings.inOutCubic;
const quad = quadPoint;

/** Nozzle tip position at a (possibly fractional) scene-local frame. */
export function tipAt(frame: number): Point {
  const [a0, a1] = TIMING.moveToA;
  const [b0, b1] = TIMING.moveToB;
  if (frame <= a0) return START;
  if (frame < a1) return lerp(START, TARGET_A, ease((frame - a0) / (a1 - a0)));
  if (frame <= b0) return TARGET_A;
  if (frame < b1) return quad(TARGET_A, ARC_CONTROL, TARGET_B, ease((frame - b0) / (b1 - b0)));
  return TARGET_B;
}

/** Recent tip positions (oldest first) for the fading motion trail. */
export function trailPoints(frame: number, step = 0.5): Point[] {
  const first = Math.max(TIMING.moveToA[0], frame - TIMING.trailFrames);
  const points: Point[] = [];
  for (let f = first; f <= frame + 1e-9; f += step) points.push(tipAt(f));
  return points;
}
