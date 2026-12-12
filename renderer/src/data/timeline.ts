/** Pure, deterministic frame logic shared by components and tests. */
import { storyboardPalette } from "../design/tokens";
import type { Caption, RenderManifest, Scene } from "./schema";

export function validateManifest(m: RenderManifest): string[] {
  const errors: string[] = [];
  const total = m.video.duration_in_frames;
  if (total < Math.ceil(m.video.narration_duration_seconds * m.video.fps - 1e-6)) {
    errors.push("timeline must cover the complete narration audio");
  }
  let cursor = 0;
  m.scenes.forEach((scene, index) => {
    if (scene.sequence_order !== index + 1) errors.push(`${scene.scene_id}: out of order`);
    if (scene.start_frame !== cursor || scene.end_frame <= scene.start_frame) {
      errors.push(`${scene.scene_id}: scenes must be contiguous with positive length`);
    }
    let beatCursor = scene.start_frame;
    for (const beat of scene.beats) {
      if (beat.start_frame !== beatCursor || beat.end_frame <= beat.start_frame) {
        errors.push(`${beat.beat_id}: beats must tile their scene`);
      }
      beatCursor = beat.end_frame;
    }
    if (beatCursor !== scene.end_frame) errors.push(`${scene.scene_id}: beats must end with the scene`);
    cursor = scene.end_frame;
  });
  if (cursor !== total) errors.push("scenes must end at the final frame");

  let previousEnd = 0;
  for (const caption of m.captions.items) {
    if (caption.start_frame < previousEnd || caption.end_frame <= caption.start_frame) {
      errors.push(`${caption.caption_id}: captions must not overlap`);
    }
    if (caption.end_frame > total) errors.push(`${caption.caption_id}: caption beyond final frame`);
    if (caption.lines.length > m.captions.style.max_lines) errors.push(`${caption.caption_id}: too many lines`);
    if (caption.words.map((w) => w.text).join(" ") !== caption.text) {
      errors.push(`${caption.caption_id}: caption text must equal its words`);
    }
    if (wordsByLine(caption) === null) errors.push(`${caption.caption_id}: lines must contain its words verbatim`);
    previousEnd = caption.end_frame;
  }
  for (const [key, expected] of Object.entries(storyboardPalette)) {
    const actual = m.style[key as keyof typeof storyboardPalette];
    if (actual.toUpperCase() !== expected.toUpperCase()) {
      errors.push(`style.${key} ${actual} differs from the renderer design system ${expected}`);
    }
  }
  const area = m.captions.style.area;
  const reserved = m.safe_areas.captions;
  if (area.x !== reserved.x || area.y !== reserved.y || area.width !== reserved.width || area.height !== reserved.height) {
    errors.push("caption area must equal the storyboard caption safe area");
  }
  return errors;
}

/** Index of the scene active at a frame, or -1 outside the timeline. */
export function sceneIndexAtFrame(scenes: readonly Scene[], frame: number): number {
  return scenes.findIndex((scene) => frame >= scene.start_frame && frame < scene.end_frame);
}

export function beatIndexAtFrame(scene: Scene, frame: number): number {
  return scene.beats.findIndex((beat) => frame >= beat.start_frame && frame < beat.end_frame);
}

export function captionAtFrame(captions: readonly Caption[], frame: number): Caption | null {
  return captions.find((caption) => frame >= caption.start_frame && frame < caption.end_frame) ?? null;
}

/** Split caption words into its lines; null if the lines are not the words verbatim. */
export function wordsByLine(caption: Caption): number[][] | null {
  const result: number[][] = [];
  let index = 0;
  for (const line of caption.lines) {
    const indices: number[] = [];
    const parts: string[] = [];
    while (index < caption.words.length && parts.join(" ") !== line) {
      parts.push(caption.words[index]!.text);
      indices.push(index);
      index += 1;
      if (parts.join(" ").length > line.length) return null;
    }
    if (parts.join(" ") !== line) return null;
    result.push(indices);
  }
  return index === caption.words.length ? result : null;
}

/**
 * The word being spoken at a frame: the last word whose start has passed, so the
 * highlight holds through short gaps. -1 before the first word starts.
 */
export function activeWordIndex(caption: Caption, frame: number, fps: number): number {
  const time = frame / fps;
  let active = -1;
  caption.words.forEach((word, index) => {
    if (word.start_seconds <= time + 1e-9) active = index;
  });
  return active;
}
