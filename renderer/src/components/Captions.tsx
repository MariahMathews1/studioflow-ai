import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import type { RenderManifest } from "../data/schema";
import { activeWordIndex, captionAtFrame, wordsByLine } from "../data/timeline";

/**
 * Word-timed captions from captions.json. Text is the approved script, verbatim.
 * Word times come from local recognition (some estimated); the active-word highlight
 * is therefore approximate. showTimingProvenance underlines non-recognized words.
 */
export const Captions: React.FC<{
  captions: RenderManifest["captions"];
  showTimingProvenance?: boolean;
}> = ({ captions, showTimingProvenance = false }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const caption = captionAtFrame(captions.items, frame);
  if (!caption) return null;
  const lines = wordsByLine(caption) ?? [caption.words.map((_, i) => i)];
  const active = activeWordIndex(caption, frame, fps);
  const local = frame - caption.start_frame;
  const enter = interpolate(local, [0, 5], [0, 1], { extrapolateRight: "clamp" });
  const { style } = captions;

  return (
    <div style={{
      position: "absolute", left: style.area.x, top: style.area.y, width: style.area.width,
      height: style.area.height, display: "flex", alignItems: "center", justifyContent: "center",
    }}>
      <div style={{
        padding: "18px 30px", borderRadius: 30, background: "rgba(11, 18, 32, 0.62)",
        boxShadow: "0 10px 40px rgba(0,0,0,0.35)", opacity: enter,
        transform: `translateY(${(1 - enter) * 14}px) scale(${0.97 + 0.03 * enter})`,
        fontFamily: `${style.font_family}, 'Helvetica Neue', Arial, sans-serif`,
        fontWeight: style.font_weight, fontSize: style.font_px, lineHeight: 1.18, textAlign: "center",
        color: style.text_color, letterSpacing: -0.5,
      }}>
        {lines.slice(0, style.max_lines).map((indices, lineIndex) => (
          <div key={lineIndex} style={{ whiteSpace: "nowrap" }}>
            {indices.map((index, position) => {
              const word = caption.words[index]!;
              const isActive = index === active;
              return (
                <React.Fragment key={index}>
                  {position ? " " : null}
                  <span style={{
                    color: isActive ? style.active_word_color : style.text_color,
                    textShadow: isActive ? `0 0 22px ${style.active_word_color}88` : "0 3px 14px rgba(0,0,0,0.5)",
                    textDecoration: showTimingProvenance && word.timing_source !== "recognized"
                      ? "underline dotted" : undefined,
                  }}>
                    {word.text}
                  </span>
                </React.Fragment>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
};
