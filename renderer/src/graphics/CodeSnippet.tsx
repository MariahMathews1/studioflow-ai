import React from "react";
import { colors } from "../design/tokens";
import { wave } from "../motion/easing";
import { type CodeToken, revealTokens } from "./code";

export type TokenHighlight = { color: string; amount: number };

export type CodeSnippetProps = {
  /** Top-left of the panel, in composition pixels. */
  x: number; y: number; width: number;
  lines: readonly (readonly CodeToken[])[];
  /** Characters typed so far (Infinity shows everything). */
  typed: number;
  frame: number;
  fontSize?: number;
  appear?: number;
  /** Per-token highlight by key; null/absent for none. */
  highlight?: (token: CodeToken) => TokenHighlight | null;
  /** Dim every non-highlighted token by this amount 0..1 (focus effect). */
  dimOthers?: number;
  caption?: string;
  showCaret?: boolean;
};

const TONE_COLOR = { keyword: colors.cyan, field: colors.text, plain: colors.text } as const;

/**
 * A short code-like snippet: tokens typed left to right, a blinking caret, and
 * per-token highlight chips. Symbolic templates only; it executes nothing.
 */
export const CodeSnippet: React.FC<CodeSnippetProps> = ({
  x, y, width, lines, typed, frame, fontSize = 68, appear = 1, highlight, dimOthers = 0, caption, showCaret = true,
}) => {
  if (appear <= 0) return null;
  const visible = revealTokens(lines, typed);
  const doneTyping = visible.every((line, li) => line.every((n, ti) => n === lines[li]![ti]!.text.length));
  const caretOn = showCaret && (!doneTyping || wave(frame, 30) > -0.2);
  let caretPlaced = false;
  return (
    <div style={{
      position: "absolute", left: x, top: y, width, opacity: appear,
      transform: `translateY(${(1 - appear) * 24}px)`, padding: "30px 38px 34px",
      borderRadius: 28, background: "rgba(15, 23, 42, 0.88)", border: `2px solid ${colors.line}`,
      boxShadow: "0 20px 60px rgba(0,0,0,0.45)",
    }}>
      {caption ? (
        <div style={{ fontSize: 26, fontWeight: 600, letterSpacing: 3, color: colors.muted, marginBottom: 14 }}>
          {caption}
        </div>
      ) : null}
      {lines.map((line, li) => (
        <div key={li} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: fontSize * 0.28,
          fontSize, fontWeight: 700, lineHeight: 1.3, fontFeatureSettings: "'tnum', 'zero'" }}>
          {line.map((token, ti) => {
            const shown = visible[li]![ti]!;
            const h = highlight?.(token) ?? null;
            const amount = h?.amount ?? 0;
            const isLastShown = !caretPlaced && shown < token.text.length;
            if (isLastShown) caretPlaced = true;
            if (shown === 0 && !isLastShown) return null;
            const base = TONE_COLOR[token.tone ?? "plain"];
            const dim = h ? 1 : 1 - 0.6 * dimOthers;
            return (
              <span key={ti} style={{
                position: "relative", padding: "2px 10px", borderRadius: 14,
                color: amount > 0.05 ? h!.color : base, opacity: dim,
                background: amount > 0 ? `${h!.color}${Math.round(amount * 0x2e).toString(16).padStart(2, "0")}` : "transparent",
                boxShadow: amount > 0 ? `0 0 ${24 * amount}px ${h!.color}66, inset 0 0 0 ${2 * amount}px ${h!.color}` : "none",
                transform: `scale(${1 + 0.08 * amount})`, display: "inline-block",
              }}>
                {token.text.slice(0, shown)}
                {isLastShown && caretOn ? <Caret size={fontSize} /> : null}
              </span>
            );
          })}
          {li === lines.length - 1 && !caretPlaced && caretOn ? <Caret size={fontSize} /> : null}
        </div>
      ))}
    </div>
  );
};

const Caret: React.FC<{ size: number }> = ({ size }) => (
  <span style={{ display: "inline-block", width: size * 0.09, height: size * 0.95, marginLeft: 4,
    verticalAlign: "middle", background: colors.cyan, borderRadius: 3, boxShadow: `0 0 12px ${colors.cyan}` }} />
);
