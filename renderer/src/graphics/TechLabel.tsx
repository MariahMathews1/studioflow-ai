import React from "react";
import { colors } from "../design/tokens";

export type TechLabelProps = {
  text: string;
  x: number; y: number;
  /** Which point of the label sits at (x, y). */
  anchor?: "center" | "left" | "right";
  /** 0..1 entrance (fade + rise). */
  appear: number;
  tone?: "neutral" | "cyan" | "amber" | "illustrative" | "source";
  size?: number;
  maxWidth?: number;
};

const TONES = {
  neutral: { border: colors.line, text: colors.text, style: "solid" },
  cyan: { border: colors.cyan, text: colors.text, style: "solid" },
  amber: { border: colors.amber, text: colors.text, style: "solid" },
  illustrative: { border: colors.amber, text: colors.amber, style: "dashed" },
  /** Attribution of an example to a named project (e.g. "Klipper example"). */
  source: { border: colors.purple, text: colors.purple, style: "solid" },
} as const;

/** Technical callout pill (HTML, positioned in composition pixels). */
export const TechLabel: React.FC<TechLabelProps> = ({
  text, x, y, anchor = "center", appear, tone = "neutral", size = 44, maxWidth = 600,
}) => {
  if (appear <= 0) return null;
  const t = TONES[tone];
  const shift = anchor === "center" ? "-50%" : anchor === "right" ? "-100%" : "0%";
  return (
    <div style={{
      position: "absolute", left: x, top: y, width: "max-content", maxWidth,
      transform: `translate(${shift}, -50%) translateY(${(1 - appear) * 16}px)`, opacity: appear,
      padding: "10px 24px", borderRadius: 20, border: `3px ${t.style} ${t.border}`,
      background: "rgba(15, 23, 42, 0.86)", color: t.text, fontSize: size, fontWeight: 600,
      lineHeight: 1.15, textAlign: "center", boxShadow: "0 10px 30px rgba(0,0,0,0.35)",
    }}>
      {text}
    </div>
  );
};
