/**
 * Frame resolution for visual compositions. Pure: no React or Remotion imports.
 *
 * Timing comes only from the storyboard outline: beats tile their scene and scenes
 * tile the video, so cumulative beat durations give exact frame windows. A step's
 * window is [beat.start + beat.duration * step.start, beat.start + beat.duration * step.end).
 *
 * Execution semantics (also stated in the catalog's timing rules):
 * - An element is visible from its first step's start until its exit ends (or scene end).
 * - Several steps of one operation split that operation into consecutive parts:
 *   its progress is the mean of the steps' eased progress, so it is monotonic and
 *   continuous across beats (no reset, no jump).
 * - highlight is per target: a new highlight rises while earlier targets fade by the
 *   same amount, so emphasis hands over smoothly and the latest one holds.
 * - exit fades the whole element; it is the last step.
 */
import { clamp, easings, progress, type Easing } from "../motion/easing";
import type { AnimationStep, StoryboardOutline, VisualComposition } from "./schema.generated";

export type Element = VisualComposition["scenes"][number]["elements"][number];
export type Operation = AnimationStep["operation"];

export type BeatWindow = {
  readonly beatId: string;
  readonly component: string;
  readonly illustrative: boolean;
  /** Scene-local frames: start inclusive, end exclusive. */
  readonly start: number;
  readonly end: number;
  readonly duration: number;
};

export type SceneWindow = {
  readonly sceneId: string;
  /** Global frames. */
  readonly start: number;
  readonly end: number;
  readonly beats: readonly BeatWindow[];
};

export type Timeline = { readonly totalFrames: number; readonly scenes: readonly SceneWindow[] };

export function buildTimeline(outline: StoryboardOutline): Timeline {
  let cursor = 0;
  const scenes = outline.scenes.map((scene) => {
    let local = 0;
    const beats = scene.beats.map((beat) => {
      const window = { beatId: beat.beat_id, component: beat.component, illustrative: beat.is_illustrative_example,
        start: local, end: local + beat.duration_frames, duration: beat.duration_frames };
      local = window.end;
      return window;
    });
    const window = { sceneId: scene.scene_id, start: cursor, end: cursor + local, beats };
    cursor = window.end;
    return window;
  });
  return { totalFrames: cursor, scenes };
}

/** The scene containing a global frame (clamped to the first/last scene). */
export function sceneAt(timeline: Timeline, frame: number): SceneWindow {
  const found = timeline.scenes.find((scene) => frame >= scene.start && frame < scene.end);
  if (found) return found;
  return frame < timeline.scenes[0]!.start ? timeline.scenes[0]! : timeline.scenes[timeline.scenes.length - 1]!;
}

/** The beat containing a scene-local frame (clamped). */
export function beatAt(scene: SceneWindow, frame: number): BeatWindow {
  const found = scene.beats.find((beat) => frame >= beat.start && frame < beat.end);
  if (found) return found;
  return frame < 0 ? scene.beats[0]! : scene.beats[scene.beats.length - 1]!;
}

export const EASINGS: Record<AnimationStep["easing"], Easing> = {
  linear: easings.linear,
  in_out_cubic: easings.inOutCubic,
  out_cubic: easings.outCubic,
  in_cubic: easings.inCubic,
  out_quad: easings.outQuad,
  in_out_sine: easings.inOutSine,
  out_back: easings.outBack,
};

export type StepWindow = { readonly step: AnimationStep; readonly start: number; readonly end: number };

export class CompositionTimingError extends Error {}

/** Scene-local frame windows for an element's steps. */
export function stepWindows(element: Element, scene: SceneWindow): StepWindow[] {
  return element.animations.map((step) => {
    const beat = scene.beats.find((b) => b.beatId === step.beat_id);
    if (!beat) throw new CompositionTimingError(`${element.element_id}: ${step.beat_id} is not in ${scene.sceneId}`);
    const start = beat.start + beat.duration * step.start;
    const end = beat.start + beat.duration * step.end;
    if (!(end > start)) throw new CompositionTimingError(`${element.element_id}: empty window in ${step.beat_id}`);
    return { step, start, end };
  });
}

export type ElementState = {
  /** Drawn at all on this frame. */
  readonly visible: boolean;
  /** 1 until exit starts, then 1 → 0. */
  readonly fade: number;
  /** Frames since the element became visible (negative before). */
  readonly age: number;
  readonly has: (operation: Operation) => boolean;
  /** Combined 0..1 progress of an operation (0 when it has no steps). */
  readonly progress: (operation: Operation) => number;
  /** First window of an operation, for primitives that run their own clock. */
  readonly window: (operation: Operation) => { start: number; end: number } | null;
  /** Highlight amount 0..1 per target. */
  readonly highlights: ReadonlyMap<string, number>;
  readonly highlight: (target: string) => number;
};

const stepProgress = (w: StepWindow, frame: number) => progress(frame, w.start, w.end, EASINGS[w.step.easing]);

export function elementState(element: Element, scene: SceneWindow, frame: number): ElementState {
  const windows = stepWindows(element, scene);
  const byOp = new Map<Operation, StepWindow[]>();
  for (const w of windows) byOp.set(w.step.operation, [...(byOp.get(w.step.operation) ?? []), w]);

  const exit = byOp.get("exit")?.[0] ?? null;
  const first = windows[0]!;
  const visible = frame >= first.start && (exit === null || frame < exit.end);

  const highlights = new Map<string, number>();
  for (const w of byOp.get("highlight") ?? []) {
    const p = stepProgress(w, frame);
    if (p <= 0) continue;
    const target = w.step.target!;
    for (const [key, amount] of highlights) if (key !== target) highlights.set(key, amount * (1 - p));
    const old = highlights.get(target) ?? 0;
    highlights.set(target, old + (1 - old) * p);
  }

  return {
    visible,
    fade: exit ? 1 - stepProgress(exit, frame) : 1,
    age: frame - first.start,
    has: (op) => byOp.has(op),
    progress: (op) => {
      const list = byOp.get(op);
      if (!list) return 0;
      return clamp(list.reduce((sum, w) => sum + stepProgress(w, frame), 0) / list.length);
    },
    window: (op) => {
      const w = byOp.get(op)?.[0];
      return w ? { start: w.start, end: w.end } : null;
    },
    highlights,
    highlight: (target) => highlights.get(target) ?? 0,
  };
}

/** Sequential reveal of item i of n driven by one 0..1 progress (items overlap slightly). */
export const staggered = (p: number, index: number, count: number, overlap = 0.35): number => {
  if (count <= 1) return clamp(p);
  const span = 1 / (count - (count - 1) * overlap);
  const start = index * span * (1 - overlap);
  return clamp((p - start) / span);
};
