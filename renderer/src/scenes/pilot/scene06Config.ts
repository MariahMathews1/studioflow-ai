/**
 * Scene 06 (Klipper example: hardware details + coordinates → stepper positions and
 * step timing; different machines; the four-stage chain): pilot-specific geometry.
 * Machine outlines and paths are deliberately generic shapes asserting no mechanism.
 * Pure: safe to import in tests.
 */
import type { Point } from "../../motion/geometry";

export const INPUTS = {
  coordinates: { center: { x: 300, y: 470 }, width: 400, height: 240 },
  hardware: { center: { x: 780, y: 470 }, width: 400, height: 240 },
} as const;
export const CALC = { center: { x: 540, y: 770 }, width: 560, height: 160 } as const;

export const POSITION_TRACK = { left: 110, right: 470, y: 1040, steps: 8, targetStep: 5 } as const;
export const TICKS = { x: 548, width: 220, y: 1040, count: 6 } as const;
export const MOTOR = { center: { x: 880, y: 1040 }, size: 170, stepDegrees: 30 } as const;
export const OUTPUT_LABEL_Y = 1172;

/** Discrete stepper position along the track after `steps` steps (stepper motion is quantized). */
export const stepPosition = (steps: number): number =>
  POSITION_TRACK.left + ((POSITION_TRACK.right - POSITION_TRACK.left) * Math.min(POSITION_TRACK.steps, Math.floor(steps)))
    / POSITION_TRACK.steps;

/** Two generic machine outlines (unit space) with distinct illustrative movement paths. */
export const MACHINES: readonly { box: { x: number; y: number; width: number; height: number };
  outline: readonly (readonly Point[])[]; path: readonly Point[] }[] = [
  {
    box: { x: 96, y: 470, width: 420, height: 560 },
    // Box frame: base, two uprights, top bar, a cross rail.
    outline: [
      [{ x: 0.06, y: 0.96 }, { x: 0.94, y: 0.96 }],
      [{ x: 0.1, y: 0.96 }, { x: 0.1, y: 0.06 }, { x: 0.9, y: 0.06 }, { x: 0.9, y: 0.96 }],
      [{ x: 0.1, y: 0.3 }, { x: 0.9, y: 0.3 }],
    ],
    // Back-and-forth raster.
    path: [
      { x: 0.22, y: 0.48 }, { x: 0.78, y: 0.48 }, { x: 0.78, y: 0.6 }, { x: 0.22, y: 0.6 }, { x: 0.22, y: 0.72 },
      { x: 0.78, y: 0.72 }, { x: 0.78, y: 0.84 }, { x: 0.22, y: 0.84 },
    ],
  },
  {
    box: { x: 564, y: 470, width: 420, height: 560 },
    // Tall frame: base and a tower that narrows toward the top.
    outline: [
      [{ x: 0.06, y: 0.96 }, { x: 0.94, y: 0.96 }],
      [{ x: 0.14, y: 0.96 }, { x: 0.36, y: 0.06 }, { x: 0.64, y: 0.06 }, { x: 0.86, y: 0.96 }],
      [{ x: 0.5, y: 0.06 }, { x: 0.5, y: 0.34 }],
    ],
    // An inward spiral.
    path: Array.from({ length: 49 }, (_, i) => {
      const a = (i / 48) * Math.PI * 4;
      const r = 0.26 * (1 - (i / 48) * 0.7);
      return { x: 0.5 + r * Math.cos(a), y: 0.68 + r * 0.42 * Math.sin(a) };
    }),
  },
];

/** The final chain: four stages in a compact vertical column within the upper safe area. */
export const CHAIN = { x: 150, width: 780, height: 170, centers: [340, 560, 780, 1000] } as const;
