/**
 * Scene 03 (G-code → illustrative square route): pilot-specific geometry and timing.
 * The square is a simplified illustrative toolpath. It is not an executable program
 * and shows no commands. Pure: safe to import in tests.
 */
import { easings, progress } from "../../motion/easing";
import { type Point, pointAlongSides } from "../../motion/geometry";
import type { LocalBeat } from "../../storyboard/beats";

export const GRID = { x: 140, y: 400, width: 800, height: 800, cell: 80 } as const;

const at = (column: number, row: number): Point => ({ x: GRID.x + column * GRID.cell, y: GRID.y + GRID.height - row * GRID.cell });

/** Corners in route order: start bottom-left, counter-clockwise on screen. Unnumbered on screen. */
export const CORNERS: readonly Point[] = [at(2, 2), at(8, 2), at(8, 8), at(2, 8)];

/** Where the instruction marks gather in beat 1, and the label's centre/header positions. */
export const MARK_CLUSTER = { x: 240, width: 600, top: 600, gap: 44 } as const;
export const LABEL = { centerTop: 690, headerTop: 222, size: 150, headerScale: 0.56 } as const;

/**
 * Per-side progress (0..1) of the route at a scene-local frame. Sides 1–3 trace in
 * beat 3 and side 4 in beat 4 (fractions of each beat, so retiming stays in step).
 */
export function sideProgress(frame: number, traceBeat: LocalBeat, closeBeat: LocalBeat): [number, number, number, number] {
  const f = (beat: LocalBeat, a: number, b: number) =>
    progress(frame, beat.start + beat.duration * a, beat.start + beat.duration * b, easings.inOutCubic);
  return [f(traceBeat, 0.12, 0.38), f(traceBeat, 0.44, 0.68), f(traceBeat, 0.74, 0.98), f(closeBeat, 0, 0.36)];
}

/** Marker position: always on the route, continuous across the beat 3 → 4 boundary. */
export const markerAt = (sides: readonly number[]): Point => pointAlongSides(CORNERS, sides, true);

/** Fraction of the closed square's perimeter traced (sides are equal). */
export const routeProgress = (sides: readonly number[]): number => sides.reduce((a, b) => a + b, 0) / sides.length;
