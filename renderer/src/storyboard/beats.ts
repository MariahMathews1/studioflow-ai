/**
 * Scene-local beat timing. Compositions read beat windows from the manifest rather
 * than hardcoding frame numbers, so animation stays anchored to the storyboard.
 * Pure: safe to import in tests.
 */
import type { Scene } from "../data/schema";

export type LocalBeat = {
  readonly id: string;
  readonly component: string;
  /** Scene-local frames: start inclusive, end exclusive. */
  readonly start: number;
  readonly end: number;
  readonly duration: number;
  readonly onScreenText: readonly string[];
};

export function localBeats(scene: Scene): LocalBeat[] {
  return scene.beats.map((beat) => ({
    id: beat.beat_id,
    component: beat.component,
    start: beat.start_frame - scene.start_frame,
    end: beat.end_frame - scene.start_frame,
    duration: beat.end_frame - beat.start_frame,
    onScreenText: beat.on_screen_text,
  }));
}

/** Index of the beat containing a scene-local frame (clamped to the first/last beat). */
export function localBeatIndex(beats: readonly LocalBeat[], frame: number): number {
  if (beats.length === 0) return -1;
  const index = beats.findIndex((beat) => frame >= beat.start && frame < beat.end);
  if (index >= 0) return index;
  return frame < beats[0]!.start ? 0 : beats.length - 1;
}

/** Frames elapsed since a beat started (negative before it). */
export const sinceBeat = (beat: LocalBeat, frame: number): number => frame - beat.start;

/** A frame at fraction f of a beat (fraction-based timing survives small re-timings). */
export const atFraction = (beat: LocalBeat, f: number): number => beat.start + beat.duration * f;

/** The beat's on-screen text at an index, failing loudly if the storyboard lacks it. */
export function beatText(beat: LocalBeat, index: number): string {
  const text = beat.onScreenText[index];
  if (text === undefined) throw new Error(`${beat.id} has no on-screen text at index ${index}`);
  return text;
}
