import React from "react";
import { colors } from "../design/tokens";
import type { RenderManifest, Rect } from "../data/schema";

const Box: React.FC<{ rect: Rect; color: string; label: string }> = ({ rect, color, label }) => (
  <div style={{ position: "absolute", left: rect.x, top: rect.y, width: rect.width, height: rect.height,
    border: `3px dashed ${color}`, boxSizing: "border-box" }}>
    <span style={{ position: "absolute", top: 6, left: 10, fontSize: 24, fontWeight: 600, color }}>{label}</span>
  </div>
);

/** Development overlay for the storyboard safe areas (off in renders by default). */
export const SafeAreaGuides: React.FC<{ areas: RenderManifest["safe_areas"] }> = ({ areas }) => (
  <>
    <Box rect={areas.content} color={colors.cyan} label="content safe area" />
    <Box rect={areas.captions} color={colors.amber} label="caption area" />
    <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: areas.platform_ui_bottom_px,
      background: "repeating-linear-gradient(45deg, rgba(248,113,113,0.12) 0 14px, transparent 14px 28px)" }}>
      <span style={{ position: "absolute", top: 8, left: 16, fontSize: 24, color: "#F87171" }}>platform UI</span>
    </div>
  </>
);
