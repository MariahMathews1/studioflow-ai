/**
 * Scene 04 (symbolic G1 template → axes → E/F → absolute vs relative references):
 * pilot-specific geometry. All positions are illustrative. No coordinates, units or
 * machine dimensions are shown or implied. Pure: safe to import in tests.
 */
import { colors } from "../../design/tokens";
import type { Point } from "../../motion/geometry";

export const CODE = { x: 72, width: 936, centerY: 610, headerY: 300, fontSize: 64 } as const;

/** Field key → highlight colour (X/Y/Z match the axis colours of the viewport gizmo). */
export const FIELD_COLORS: Readonly<Record<string, string>> = {
  X: colors.cyan, Y: colors.purple, Z: colors.amber, E: colors.amber, F: colors.cyan,
};

/** Compact three-axis diagram (oblique view: X right-down, Y left-down, Z up). */
export const AXES3 = {
  origin: { x: 540, y: 950 },
  length: 300,
  directions: { X: { x: 0.92, y: 0.4 }, Y: { x: -0.92, y: 0.4 }, Z: { x: 0, y: -1 } },
  /** An illustrative point, as fractions of each axis length. */
  sample: { X: 0.62, Y: 0.45, Z: 0.55 },
} as const;

export type AxisKey = keyof typeof AXES3.directions;
export const AXIS_KEYS: readonly AxisKey[] = ["X", "Y", "Z"];

export const axisPoint = (key: AxisKey, fraction: number): Point => ({
  x: AXES3.origin.x + AXES3.directions[key].x * AXES3.length * fraction,
  y: AXES3.origin.y + AXES3.directions[key].y * AXES3.length * fraction,
});

/** The sample point and its floor projection (X + Y components). */
export function samplePoint(): { floor: Point; point: Point } {
  const s = AXES3.sample;
  const floor = {
    x: AXES3.origin.x + (AXES3.directions.X.x * s.X + AXES3.directions.Y.x * s.Y) * AXES3.length,
    y: AXES3.origin.y + (AXES3.directions.X.y * s.X + AXES3.directions.Y.y * s.Y) * AXES3.length,
  };
  return { floor, point: { x: floor.x, y: floor.y - s.Z * AXES3.length } };
}

/** E/F mapping cards (beat 3). */
export const MAPPING_ROWS = [{ key: "E", y: 660 }, { key: "F", y: 920 }] as const;

/** Two matching one-dimensional diagrams (beats 4–6): same three points on each. */
export const LINE = { left: 130, right: 960 } as const;
export const REFERENCE_X = { origin: 178, current: 452, target: 822 } as const;
export const DIAGRAMS = [
  { mode: "absolute", panelY: 450, axisY: 680, from: "origin" },
  { mode: "relative", panelY: 840, axisY: 1070, from: "current" },
] as const;
export const DIAGRAM_PANEL_HEIGHT = 330;
