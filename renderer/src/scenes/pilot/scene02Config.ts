/**
 * Scene 02 (digital model → slicer → layers): pilot-specific geometry the storyboard
 * does not carry. The model is an original, abstract vase-like form. Its proportions,
 * layer count and positions are illustrative only. They imply no real dimensions, layer
 * heights or printer capability. Pure: safe to import in tests.
 */
import { clamp, easings, mix } from "../../motion/easing";
import type { Point } from "../../motion/geometry";

/** Model height and maximum radius in px at pose scale 1. */
export const MODEL = { height: 380, radius: 150 } as const;
/** Symbolic layer count (not a real slicing resolution). */
export const LAYER_COUNT = 8;

/** Radius shape (fraction of MODEL.radius) at height fractions, smoothly interpolated. */
const PROFILE_KEYS: readonly [number, number][] = [[0, 0.62], [0.36, 0.96], [0.8, 0.5], [1, 0.66]];

export function profileShape(t: number): number {
  const x = clamp(t);
  for (let i = 1; i < PROFILE_KEYS.length; i += 1) {
    const [t0, r0] = PROFILE_KEYS[i - 1]!;
    const [t1, r1] = PROFILE_KEYS[i]!;
    if (x <= t1) return mix(r0, r1, easings.inOutSine((x - t0) / (t1 - t0)));
  }
  return PROFILE_KEYS[PROFILE_KEYS.length - 1]![1];
}

export const modelProfile = (scale: number) => (t: number) => profileShape(t) * MODEL.radius * scale;

/** Model + viewport panel pose: panel centre and uniform scale. */
export type Pose = { x: number; y: number; scale: number };
export const PANEL = { width: 412, height: 520 } as const;
/** Beat 1 label centres (under the printer and the model viewport). */
export const INTRO_LABELS = { printer: { x: 300, y: 1088 }, model: { x: 794, y: 1062 } } as const;
/** Base centre of the model in panel-local coordinates (panel centred at 0, 0). */
export const MODEL_BASE_LOCAL: Point = { x: 0, y: 172 };

export const POSES: { readonly intro: Pose; readonly flow: Pose } = {
  /** Beat 1: beside the printer. */
  intro: { x: 794, y: 736, scale: 1 },
  /** Beat 2: first stage of the flow. */
  flow: { x: 252, y: 470, scale: 0.56 },
};

export const PRINTER = { x: 66, y: 470, width: 470, height: 530 } as const;

export const SLICER = { center: { x: 762, y: 470 }, width: 372, height: 236 } as const;

/** Layer stack poses: centre x, base y, profile scale and exploded gap. */
export type StackPose = { cx: number; baseY: number; scale: number; gap: number };
export const STACK_POSES: { readonly emerge: StackPose; readonly exploded: StackPose } = {
  emerge: { cx: 540, baseY: 1186, scale: 0.8, gap: 0 },
  exploded: { cx: 384, baseY: 1176, scale: 1.08, gap: 17 },
};

export function mixPose<T extends Pose | StackPose>(a: T, b: T, t: number): T {
  const out: Record<string, number> = {};
  for (const key of Object.keys(a)) {
    out[key] = mix((a as Record<string, number>)[key]!, (b as Record<string, number>)[key]!, t);
  }
  return out as T;
}

export const layerHeight = (pose: StackPose) => (MODEL.height * pose.scale) / LAYER_COUNT;

/** Screen y of the vertical middle of layer `index` in a stack pose. */
export const layerMidY = (pose: StackPose, index: number) =>
  pose.baseY - index * (layerHeight(pose) + pose.gap) - layerHeight(pose) / 2;

/** Instruction-mark column beside the exploded stack. */
export const MARKS = { x: 612, width: 392 } as const;

/** Final mark row positions; Scene 03 starts its instruction marks here for continuity. */
export const FINAL_MARK_ROWS: readonly Point[] = Array.from({ length: LAYER_COUNT }, (_, i) => ({
  x: MARKS.x, y: layerMidY(STACK_POSES.exploded, i),
}));
