import React from "react";
import { colors } from "../design/tokens";

export type TimingTicksProps = {
  x: number; y: number; width: number;
  count: number;
  /** Number of ticks lit so far (fractional part fades the next one in). */
  lit: number;
  appear?: number;
  height?: number;
};

/** A row of abstract, evenly spaced timing ticks that light in order (no numeric meaning). */
export const TimingTicks: React.FC<TimingTicksProps> = ({ x, y, width, count, lit, appear = 1, height = 56 }) => (
  <g opacity={appear}>
    <line x1={x} y1={y} x2={x + width} y2={y} stroke={colors.line} strokeWidth={4} strokeLinecap="round" />
    {Array.from({ length: count }, (_, i) => {
      const cx = x + (width * (i + 0.5)) / count;
      const on = Math.min(1, Math.max(0, lit - i));
      return (
        <g key={i}>
          <line x1={cx} y1={y - height / 2} x2={cx} y2={y + height / 2} stroke={colors.muted} strokeWidth={6}
            strokeLinecap="round" opacity={0.45} />
          <line x1={cx} y1={y - (height / 2) * on} x2={cx} y2={y + (height / 2) * on} stroke={colors.amber} strokeWidth={8}
            strokeLinecap="round" opacity={on} />
        </g>
      );
    })}
  </g>
);
