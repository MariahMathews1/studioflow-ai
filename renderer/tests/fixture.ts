import type { RenderManifest } from "../src/data/schema";

const sha = "a".repeat(64);
const uuid = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;

/** A small valid manifest: two scenes over 120 frames, two captions. */
export function fixtureManifest(): RenderManifest {
  return {
    schema: "studioflow.render-manifest.v1",
    identity: {
      project_id: uuid(1), workflow_id: uuid(2), script_id: uuid(3), script_revision: 1, script_sha256: sha,
      narration_fingerprint: "0123456789abcdef", narration_sha256: sha, storyboard_id: uuid(4),
      storyboard_execution_id: uuid(5), caption_fingerprint: "fedcba9876543210", captions_srt_sha256: sha,
    },
    video: { width: 1080, height: 1920, fps: 30, duration_in_frames: 120, narration_duration_seconds: 3.9 },
    audio: { file: "prepared/current/narration.wav", sha256: sha, voice: "af_heart", model: "hexgrad/Kokoro-82M" },
    style: { background: "#0B1220", surface: "#1E293B", primary: "#22D3EE", secondary: "#A78BFA",
      accent: "#F59E0B", text: "#F8FAFC", muted: "#64748B" },
    safe_areas: { content: { x: 72, y: 220, width: 936, height: 1060 },
      captions: { x: 72, y: 1320, width: 936, height: 260 }, platform_ui_bottom_px: 340 },
    scenes: [
      { scene_id: "scene-01", sequence_order: 1, segment_id: uuid(10), start_frame: 0, end_frame: 98,
        layout: "full_frame_diagram", transition_in: "none", visual_description: "Opening.",
        narration_start_seconds: 0, narration_end_seconds: 3.0,
        beats: [{ beat_id: "scene-01-beat-01", start_frame: 0, end_frame: 98, component: "moving_object",
          animation: "move_along_path", on_screen_text: ["Where to move?"], visual_description: "Nozzle.",
          motion: "Move.", is_illustrative_example: false }] },
      { scene_id: "scene-02", sequence_order: 2, segment_id: uuid(11), start_frame: 98, end_frame: 120,
        layout: "centered", transition_in: "crossfade", visual_description: "Next.",
        narration_start_seconds: 3.2, narration_end_seconds: 3.9,
        beats: [
          { beat_id: "scene-02-beat-01", start_frame: 98, end_frame: 110, component: "layer_stack",
            animation: "stack_build", on_screen_text: [], visual_description: "Layers.", motion: "Build.",
            is_illustrative_example: false },
          { beat_id: "scene-02-beat-02", start_frame: 110, end_frame: 120, component: "flow_diagram",
            animation: "draw_on", on_screen_text: ["model"], visual_description: "Flow.", motion: "Draw.",
            is_illustrative_example: false },
        ] },
    ],
    captions: {
      sync_status: "partially_estimated",
      style: { font_family: "Inter", font_weight: 700, font_px: 64, text_color: "#F8FAFC",
        active_word_color: "#22D3EE", max_lines: 2, area: { x: 72, y: 1320, width: 936, height: 260 } },
      estimated_word_count: 1, warning_count: 1,
      items: [
        { caption_id: "cap-001", segment_order: 1, text: "How does a 3D printer know", lines: ["How does a 3D", "printer know"],
          start_frame: 0, end_frame: 56, start_seconds: 0, end_seconds: 1.88, timing_source: "recognized",
          words: [["How", 0, 0.4], ["does", 0.4, 0.52], ["a", 0.52, 0.64], ["3D", 0.64, 1.1], ["printer", 1.1, 1.34],
            ["know", 1.34, 1.88]].map(([text, start, end]) => ({ text: text as string, start_seconds: start as number,
            end_seconds: end as number, timing_source: "recognized" as const })) },
        { caption_id: "cap-002", segment_order: 1, text: "where to move? —", lines: ["where to move? —"],
          start_frame: 56, end_frame: 77, start_seconds: 1.88, end_seconds: 2.57, timing_source: "mixed",
          words: [
            { text: "where", start_seconds: 1.88, end_seconds: 2.06, timing_source: "recognized" },
            { text: "to", start_seconds: 2.06, end_seconds: 2.14, timing_source: "recognized" },
            { text: "move? —", start_seconds: 2.14, end_seconds: 2.32, timing_source: "interpolated" },
          ] },
      ],
    },
    provenance: { storyboard_review_status: "unreviewed", storyboard_is_simulated: false,
      captions_review_status: "unreviewed", narration_notice: "AI-generated.", publication_status: "not_authorized",
      prepared_at: "2026-12-12T00:00:00+00:00" },
  };
}
