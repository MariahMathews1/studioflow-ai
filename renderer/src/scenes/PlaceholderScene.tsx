import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { colors } from "../design/tokens";
import type { Scene } from "../data/schema";
import { beatIndexAtFrame } from "../data/timeline";
import { isComponentType, isImplemented } from "../storyboard/components";

/** TEMPORARY development placeholder generated from real storyboard metadata. Not final artwork. */
export const PlaceholderScene: React.FC<{ scene: Scene; reasons?: readonly string[] }> = ({ scene, reasons = [] }) => {
  const local = useCurrentFrame();
  const frame = scene.start_frame + local;
  const beatIndex = Math.max(0, beatIndexAtFrame(scene, frame));
  const beat = scene.beats[beatIndex]!;
  const beatProgress = (frame - beat.start_frame) / (beat.end_frame - beat.start_frame);
  const enter = interpolate(local, [0, 8], [0, 1], { extrapolateRight: "clamp" });
  const span = scene.end_frame - scene.start_frame;
  const support = !isComponentType(beat.component) ? "unknown component"
    : isImplemented(beat.component) ? "primitives available · composition pending" : "component planned";

  return (
    <AbsoluteFill style={{ background: colors.background, color: colors.text, opacity: enter }}>
      <div style={{ position: "absolute", top: 120, left: 0, right: 0, height: 64, display: "flex",
        alignItems: "center", justifyContent: "center", fontSize: 30, fontWeight: 700, letterSpacing: 4,
        color: colors.background,
        background: `repeating-linear-gradient(-45deg, ${colors.amber} 0 26px, #D98A08 26px 52px)` }}>
        PREVIEW PLACEHOLDER · NOT FINAL ARTWORK
      </div>
      <div style={{ position: "absolute", top: 240, left: 72, width: 936 }}>
        <div style={{ fontSize: 34, fontWeight: 600, color: colors.cyan, letterSpacing: 3 }}>
          {scene.scene_id.toUpperCase()} · FRAMES {scene.start_frame}–{scene.end_frame - 1} · {scene.layout}
        </div>
        <div style={{ marginTop: 22, fontSize: 44, fontWeight: 600, lineHeight: 1.25 }}>{scene.visual_description}</div>
        <div style={{ marginTop: 44, padding: 34, borderRadius: 28, background: colors.surface,
          border: `2px solid ${colors.line}` }}>
          <div style={{ fontSize: 30, fontWeight: 600, color: colors.purple, letterSpacing: 2 }}>
            {beat.beat_id} · {beat.component} · {beat.animation} · {support}
          </div>
          <div style={{ marginTop: 16, display: "flex", gap: 14, flexWrap: "wrap" }}>
            {beat.on_screen_text.map((text) => (
              <span key={text} style={{ fontSize: 40, fontWeight: 700, padding: "8px 20px", borderRadius: 16,
                background: colors.background, border: `2px solid ${colors.cyan}` }}>{text}</span>
            ))}
          </div>
          <div style={{ marginTop: 18, fontSize: 32, lineHeight: 1.3, color: "#CBD5E1" }}>{beat.visual_description}</div>
          <div style={{ marginTop: 22, height: 10, borderRadius: 5, background: colors.line }}>
            <div style={{ width: `${Math.min(1, beatProgress) * 100}%`, height: 10, borderRadius: 5, background: colors.cyan }} />
          </div>
        </div>
        {reasons.length ? (
          <div style={{ marginTop: 22, fontSize: 28, color: colors.muted }}>Not composed: {reasons.join("; ")}</div>
        ) : null}
        <div style={{ marginTop: 34, position: "relative", height: 22 }}>
          {scene.beats.map((b, i) => (
            <div key={b.beat_id} style={{ position: "absolute", top: 0, height: 22, borderRadius: 6,
              left: `${((b.start_frame - scene.start_frame) / span) * 100}%`,
              width: `calc(${((b.end_frame - b.start_frame) / span) * 100}% - 6px)`,
              background: i === beatIndex ? colors.cyan : colors.surfaceRaised }} />
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};
