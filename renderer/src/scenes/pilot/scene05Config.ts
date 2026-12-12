/**
 * Scene 05 (firmware → move queue → coordinated move → speed/acceleration graph):
 * pilot-specific geometry. The motion profile is an illustrative trapezoid with no
 * units or values; it is not measured printer behaviour. Pure: safe to import in tests.
 */
import { trapezoidProfile } from "../../motion/curves";
import type { Point } from "../../motion/geometry";
import type { GraphBox } from "../../graphics/MotionGraph";

export const FIRMWARE = { center: { x: 540, y: 500 }, width: 560, height: 180 } as const;
export const QUEUE = { x: 210, width: 660, firstY: 1060, spacing: 92, cardHeight: 74, slots: 4 } as const;
/** Screen y of queue slot j (0 = front, nearest execution, at the bottom). */
export const queueSlotY = (slot: number) => QUEUE.firstY - slot * QUEUE.spacing;

/** Illustrative X-Y grid for the coordinated move. */
export const MOVE_GRID = { x: 200, y: 440, width: 700, height: 700, cell: 87.5 } as const;
const gridAt = (column: number, row: number): Point =>
  ({ x: MOVE_GRID.x + column * MOVE_GRID.cell, y: MOVE_GRID.y + MOVE_GRID.height - row * MOVE_GRID.cell });
/** Start and target differ in X and Y distance, so "arriving together" is visible. */
export const MOVE = { start: gridAt(1, 1), target: gridAt(7, 5) } as const;

/** One illustrative speed profile shared by the move and the graph. */
export const PROFILE = trapezoidProfile(0.3, 0.7);

/** Marker position for move progress u (0..1): distance follows the speed profile. */
export function moveAt(u: number): { point: Point; x: number; y: number } {
  const s = PROFILE.position(u);
  const point = {
    x: MOVE.start.x + (MOVE.target.x - MOVE.start.x) * s,
    y: MOVE.start.y + (MOVE.target.y - MOVE.start.y) * s,
  };
  return { point, x: point.x, y: point.y };
}

export const GRAPH: GraphBox = { x: 190, y: 560, width: 720, height: 520 };
/** Where speed is shown as height (on the constant-speed section). */
export const HEIGHT_T = 0.5;
/** Rising section shown as slope (inside the acceleration phase [0, accelEnd]). */
export const SLOPE_SPAN = { t0: 0.04, t1: 0.27 } as const;
/** Equal time steps along the rising section: equal changes in speed. */
export const STEPS: readonly (readonly [number, number])[] = [[0, 0.1], [0.1, 0.2], [0.2, 0.3]];
export const LEGEND_Y = 1210;
