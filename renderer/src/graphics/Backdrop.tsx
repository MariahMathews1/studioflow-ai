import React from "react";
import { AbsoluteFill, interpolate } from "remotion";
import { colors } from "../design/tokens";

/**
 * Channel backdrop: a soft radial vignette with a slowly drifting dot grid. Drive it
 * with the GLOBAL frame (Pilot does) so the grid stays continuous across scene cuts.
 */
export const Backdrop: React.FC<{ frame: number; idPrefix?: string; drift?: number }> = ({
  frame, idPrefix = "bg", drift = 0.35,
}) => {
  const dots = interpolate(frame, [0, 18], [0, 0.55], { extrapolateRight: "clamp" });
  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(ellipse 85% 55% at 50% 48%, #16233D 0%, ${colors.background} 70%)`,
      }}
    >
      <svg width={1080} height={1920} style={{ position: "absolute", opacity: dots }}>
        <defs>
          <pattern id={`${idPrefix}-dots`} width="44" height="44" patternUnits="userSpaceOnUse"
            patternTransform={`translate(0 ${-frame * drift})`}>
            <circle cx="22" cy="22" r="1.8" fill={colors.line} />
          </pattern>
        </defs>
        <rect width="1080" height="1920" fill={`url(#${idPrefix}-dots)`} />
      </svg>
    </AbsoluteFill>
  );
};
