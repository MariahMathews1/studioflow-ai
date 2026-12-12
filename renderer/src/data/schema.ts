/** Runtime validation of the prepared render manifest (no Remotion imports: testable in Node). */
import { z } from "zod";
import { validateManifest } from "./timeline";

const hex = z.string().regex(/^#[0-9A-Fa-f]{6}$/);
const frame = z.number().int().nonnegative();
const seconds = z.number().nonnegative();
const sha256 = z.string().regex(/^[0-9a-f]{64}$/);
const rect = z.object({
  x: z.number().int().nonnegative(),
  y: z.number().int().nonnegative(),
  width: z.number().int().positive(),
  height: z.number().int().positive(),
});

const beat = z.object({
  beat_id: z.string().regex(/^scene-\d{2}-beat-\d{2}$/),
  start_frame: frame,
  end_frame: frame,
  component: z.string().min(1),
  animation: z.string().min(1),
  on_screen_text: z.array(z.string().min(1)).max(3),
  visual_description: z.string().min(1),
  motion: z.string().min(1),
  is_illustrative_example: z.boolean(),
});

const scene = z.object({
  scene_id: z.string().regex(/^scene-\d{2}$/),
  sequence_order: z.number().int().positive(),
  segment_id: z.string().uuid(),
  start_frame: frame,
  end_frame: frame,
  layout: z.string().min(1),
  transition_in: z.string().min(1),
  visual_description: z.string().min(1),
  narration_start_seconds: seconds,
  narration_end_seconds: seconds,
  beats: z.array(beat).min(1),
});

const timingSource = z.enum(["recognized", "partial_match", "interpolated"]);
const captionWord = z.object({
  text: z.string().min(1),
  start_seconds: seconds,
  end_seconds: seconds,
  timing_source: timingSource,
});
const caption = z.object({
  caption_id: z.string().regex(/^cap-\d{3}$/),
  segment_order: z.number().int().positive(),
  text: z.string().min(1),
  lines: z.array(z.string().min(1)).min(1).max(2),
  start_frame: frame,
  end_frame: frame,
  start_seconds: seconds,
  end_seconds: seconds,
  timing_source: z.enum(["recognized", "mixed", "estimated"]),
  words: z.array(captionWord).min(1),
});

export const manifestBaseSchema = z.object({
  schema: z.literal("studioflow.render-manifest.v1"),
  identity: z.object({
    project_id: z.string().uuid(),
    workflow_id: z.string().uuid(),
    script_id: z.string().uuid(),
    script_revision: z.number().int().positive(),
    script_sha256: sha256,
    narration_fingerprint: z.string().regex(/^[0-9a-f]{16}$/),
    narration_sha256: sha256,
    storyboard_id: z.string().uuid(),
    storyboard_execution_id: z.string().uuid(),
    caption_fingerprint: z.string().regex(/^[0-9a-f]{16}$/),
    captions_srt_sha256: sha256,
  }),
  video: z.object({
    width: z.literal(1080),
    height: z.literal(1920),
    fps: z.literal(30),
    duration_in_frames: z.number().int().positive(),
    narration_duration_seconds: z.number().positive(),
  }),
  audio: z.object({ file: z.string().min(1), sha256, voice: z.string(), model: z.string() }),
  style: z.object({
    background: hex, surface: hex, primary: hex, secondary: hex, accent: hex, text: hex, muted: hex,
  }),
  safe_areas: z.object({ content: rect, captions: rect, platform_ui_bottom_px: z.number().int().positive() }),
  scenes: z.array(scene).min(1),
  captions: z.object({
    sync_status: z.enum(["word_level_recognized", "partially_estimated", "estimated"]),
    style: z.object({
      font_family: z.string().min(1),
      font_weight: z.union([z.literal(600), z.literal(700)]),
      font_px: z.number().int().positive(),
      text_color: hex,
      active_word_color: hex,
      max_lines: z.union([z.literal(1), z.literal(2)]),
      area: rect,
    }),
    estimated_word_count: z.number().int().nonnegative(),
    warning_count: z.number().int().nonnegative(),
    items: z.array(caption).min(1),
  }),
  provenance: z.object({
    storyboard_review_status: z.string(),
    storyboard_is_simulated: z.boolean(),
    captions_review_status: z.string(),
    narration_notice: z.string(),
    publication_status: z.literal("not_authorized"),
    prepared_at: z.string(),
  }),
});

export type RenderManifest = z.infer<typeof manifestBaseSchema>;
export type Scene = RenderManifest["scenes"][number];
export type Beat = Scene["beats"][number];
export type Caption = RenderManifest["captions"]["items"][number];
export type CaptionWord = Caption["words"][number];
export type Rect = RenderManifest["safe_areas"]["content"];

export const manifestSchema = manifestBaseSchema.superRefine((manifest, ctx) => {
  for (const message of validateManifest(manifest)) {
    ctx.addIssue({ code: "custom", message });
  }
});

export class ManifestError extends Error {}

export function parseManifest(input: unknown): RenderManifest {
  const result = manifestSchema.safeParse(input);
  if (!result.success) {
    const details = result.error.issues
      .slice(0, 8)
      .map((issue) => `${issue.path.join(".") || "manifest"}: ${issue.message}`)
      .join("; ");
    throw new ManifestError(`Invalid render manifest: ${details}`);
  }
  return result.data;
}
