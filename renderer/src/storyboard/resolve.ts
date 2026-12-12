/**
 * Binding of hand-built scene compositions to storyboard scenes. A composition
 * renders only when the manifest is for the same script, the scene has exactly the
 * expected beat component sequence, every component is implemented, and each beat is
 * long enough for its choreography. Otherwise the scene falls back to the labeled
 * placeholder with a stated reason. Pure: safe to import in tests.
 */
import type { Scene } from "../data/schema";
import { type ComponentType, isImplemented } from "./components";

export type SceneBinding = {
  readonly scriptId: string;
  readonly sceneId: string;
  readonly components: readonly ComponentType[];
  /** Minimum frames each beat needs for the composition's choreography. */
  readonly minBeatFrames: readonly number[];
};

export type BindingCheck = { readonly ok: true } | { readonly ok: false; readonly reason: string };

export function checkBinding(
  binding: SceneBinding, scene: Scene, scriptId: string, supported: (component: string) => boolean = isImplemented,
): BindingCheck {
  if (binding.scriptId !== scriptId) return { ok: false, reason: "composition belongs to a different script" };
  if (binding.sceneId !== scene.scene_id) return { ok: false, reason: "composition belongs to a different scene" };
  if (binding.components.length !== binding.minBeatFrames.length) {
    return { ok: false, reason: "binding is malformed" };
  }
  const actual = scene.beats.map((beat) => beat.component);
  if (actual.length !== binding.components.length || actual.some((c, i) => c !== binding.components[i])) {
    return { ok: false, reason: `beat components [${actual.join(", ")}] differ from the composition` };
  }
  const missing = binding.components.filter((c) => !supported(c));
  if (missing.length) return { ok: false, reason: `components not implemented: ${missing.join(", ")}` };
  const short = scene.beats.findIndex((beat, i) => beat.end_frame - beat.start_frame < binding.minBeatFrames[i]!);
  if (short >= 0) return { ok: false, reason: `${scene.beats[short]!.beat_id} is too short for the composition` };
  return { ok: true };
}

/** First composition whose binding matches, with every rejection reason for diagnostics. */
export function resolveComposition<T extends { readonly binding: SceneBinding }>(
  compositions: readonly T[], scene: Scene, scriptId: string,
): { readonly composition: T | null; readonly reasons: readonly string[] } {
  const reasons: string[] = [];
  for (const composition of compositions) {
    if (composition.binding.sceneId !== scene.scene_id) continue;
    const check = checkBinding(composition.binding, scene, scriptId);
    if (check.ok) return { composition, reasons };
    reasons.push(check.reason);
  }
  if (reasons.length === 0) reasons.push("no composition is defined for this scene");
  return { composition: null, reasons };
}
