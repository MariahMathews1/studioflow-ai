/**
 * Production render manifest (Phase 5.5B): the prepared render manifest plus ONE
 * validated visual composition. Pure (no Remotion imports): testable in Node.
 * Timing has a single authority, the storyboard frames prepared from the measured
 * narration; the composition timeline must reproduce them exactly.
 */
import { z } from "zod";
import { prepareComposition, type PreparedComposition } from "../composition/prepare";
import { manifestBaseSchema, type RenderManifest } from "../data/schema";
import { validateManifest } from "../data/timeline";

export const PRODUCTION_SCHEMA = "studioflow.production-render-manifest.v1";
const PILOT_PREFIX = "prepared/current";
const sha256 = z.string().regex(/^[0-9a-f]{64}$/);

export const productionManifestBaseSchema = manifestBaseSchema.extend({
  schema: z.literal(PRODUCTION_SCHEMA),
  production: z.object({
    production_id: z.string().uuid(),
    kind: z.enum(["scene_assembly", "single_generation", "review_revision"]),
    static_prefix: z.string().regex(/^prepared\/productions\/[0-9a-f-]{36}\/[0-9a-f-]{36}$/),
    visual_execution_id: z.string().uuid(),
    visual_result_sha256: sha256,
    composition_sha256: sha256,
    outline_sha256: sha256,
    selected_attempt_ids: z.array(z.string().uuid()).nullable(),
    approval_id: z.string().uuid(),
    creative_warning_count: z.number().int().nonnegative(),
    visual_fact_check_status: z.string(),
    human_review_status: z.string(),
    review_preview_only: z.literal(true),
    /** Phase 5.5C: present only for a versioned review revision of an assembly. */
    review_revision: z.object({
      revision_id: z.string().uuid(),
      sequence: z.number().int().positive(),
      revision_chain: z.array(z.string().uuid()).min(1),
      base_kind: z.enum(["scene_assembly", "review_revision"]),
      base_result_sha256: sha256,
      assembly_result_sha256: sha256,
      edited_scene_ids: z.array(z.string()).min(1),
      human_visual_review: z.enum(["pending", "approved"]),
      publication_status: z.literal("not_authorized"),
    }).optional(),
  }),
  visual: z.object({ composition: z.unknown(), outline: z.unknown() }),
  provenance: manifestBaseSchema.shape.provenance.extend({ composition_is_synthetic: z.boolean() }),
});

export type ProductionManifest = z.infer<typeof productionManifestBaseSchema>;

export class ProductionManifestError extends Error {}

/** Every cross-artifact rule: identities, asset isolation and frame-exact timing. */
export function validateProduction(m: ProductionManifest, prepared: PreparedComposition, manifestPath?: string): string[] {
  // Shared render-manifest rules (contiguous tiling, captions, palette); they never read schema.
  const errors = validateManifest(m as unknown as RenderManifest);
  const prefix = m.production.static_prefix;
  if (prefix.startsWith(PILOT_PREFIX)) errors.push("production assets must not use the pilot folder");
  if (!prefix.includes(`/${m.identity.project_id}/`)) errors.push("production folder must belong to its project");
  if (m.audio.file !== `${prefix}/narration.wav`) errors.push("narration must be this production's own prepared copy");
  if (manifestPath !== undefined && manifestPath !== `${prefix}/production-manifest.json`) {
    errors.push("manifest was loaded from a different production folder");
  }
  const id = prepared.composition.identity;
  const expected = m.identity;
  if (id.storyboard_id !== expected.storyboard_id || id.script_id !== expected.script_id
      || id.script_sha256 !== expected.script_sha256 || id.narration_fingerprint !== expected.narration_fingerprint
      || id.narration_sha256 !== expected.narration_sha256) {
    errors.push("composition identity differs from the script, narration and storyboard");
  }
  if (prepared.composition.is_synthetic_test_data !== m.provenance.composition_is_synthetic) {
    errors.push("synthetic labeling differs between composition and manifest");
  }
  const timeline = prepared.timeline;
  if (timeline.totalFrames !== m.video.duration_in_frames) errors.push("composition timeline must equal the narration timeline");
  if (timeline.scenes.length !== m.scenes.length) errors.push("composition scenes must equal storyboard scenes");
  timeline.scenes.forEach((window, i) => {
    const scene = m.scenes[i];
    if (!scene) return;
    if (window.sceneId !== scene.scene_id || window.start !== scene.start_frame || window.end !== scene.end_frame) {
      errors.push(`${scene.scene_id}: composition timing differs from the storyboard`);
    }
    window.beats.forEach((beat, k) => {
      const planned = scene.beats[k];
      if (!planned || beat.beatId !== planned.beat_id || window.start + beat.start !== planned.start_frame
          || window.start + beat.start + beat.duration !== planned.end_frame) {
        errors.push(`${planned?.beat_id ?? scene.scene_id}: beat timing differs from the storyboard`);
      }
    });
  });
  return errors;
}

export type ParsedProduction = { manifest: ProductionManifest; prepared: PreparedComposition };

export function parseProductionManifest(input: unknown, manifestPath?: string): ParsedProduction {
  const base = productionManifestBaseSchema.safeParse(input);
  if (!base.success) {
    const details = base.error.issues.slice(0, 8).map((i) => `${i.path.join(".") || "manifest"}: ${i.message}`).join("; ");
    throw new ProductionManifestError(`Invalid production manifest: ${details}`);
  }
  // Throws CompositionRenderError for an invalid composition: never a placeholder.
  const prepared = prepareComposition(base.data.visual.composition, base.data.visual.outline);
  const errors = validateProduction(base.data, prepared, manifestPath);
  if (errors.length) throw new ProductionManifestError(`Invalid production manifest: ${errors.slice(0, 8).join("; ")}`);
  return { manifest: base.data, prepared };
}
