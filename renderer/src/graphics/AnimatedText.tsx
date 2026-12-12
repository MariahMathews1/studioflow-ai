import React from "react";
import { Easing, interpolate, spring } from "remotion";
import { colors, typography } from "../design/tokens";

export type AnimatedTextProps = {
  text: string;
  /** Frame relative to this text's own clock (0 = when it starts appearing). */
  frame: number;
  fps: number;
  top: number;
  left?: number;
  width?: number;
  size?: number;
  align?: "center" | "left";
  /** Index of the cyan emphasis word (default: last word); null for none. */
  emphasis?: number | null;
  /** Frames over which the amber underline grows under the emphasis word; null for none. */
  underline?: readonly [number, number] | null;
  delay?: number;
  staggerFrames?: number;
  /** Overall opacity multiplier (e.g. for exits). */
  opacity?: number;
};

/**
 * Word-by-word spring reveal with an optional cyan emphasis word and amber underline:
 * the channel's headline treatment (first used in Scene 01).
 */
export const AnimatedText: React.FC<AnimatedTextProps> = ({
  text, frame, fps, top, left = 72, width = 936, size = typography.display.size, align = "center",
  emphasis, underline = [22, 36], delay = 3, staggerFrames = 5, opacity = 1,
}) => {
  const words = text.split(" ");
  const emphasisIndex = emphasis === undefined ? words.length - 1 : emphasis;
  const grow = underline
    ? interpolate(frame, [underline[0], underline[1]], [0, 1], {
      extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic),
    })
    : 0;
  return (
    <div style={{ position: "absolute", top, left, width, textAlign: align, opacity }}>
      <div style={{ display: "inline-flex", flexWrap: "wrap", justifyContent: align === "center" ? "center" : "flex-start",
        columnGap: Math.round(size * 0.25), rowGap: Math.round(size * 0.12), fontSize: size, fontWeight: 700,
        letterSpacing: size >= typography.display.size ? typography.display.letterSpacing : -1, lineHeight: 1.05 }}>
        {words.map((word, index) => {
          const enter = spring({ frame: frame - delay - index * staggerFrames, fps, config: { damping: 14, mass: 0.7 } });
          const emphasized = index === emphasisIndex;
          return (
            <span key={index} style={{
              position: "relative", display: "inline-block",
              color: emphasized ? colors.cyan : colors.text,
              opacity: enter, transform: `translateY(${(1 - enter) * 48}px)`,
              textShadow: emphasized ? `0 0 34px ${colors.cyan}66` : "0 6px 24px rgba(0,0,0,0.45)",
            }}>
              {word}
              {emphasized && underline ? (
                <span style={{ position: "absolute", left: 0, bottom: -14, height: 9, borderRadius: 5,
                  width: `${grow * 100}%`, background: colors.amber,
                  boxShadow: `0 0 18px ${colors.amber}99` }} />
              ) : null}
            </span>
          );
        })}
      </div>
    </div>
  );
};
