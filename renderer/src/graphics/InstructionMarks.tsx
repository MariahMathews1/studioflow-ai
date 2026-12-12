import React from "react";
import { colors } from "../design/tokens";
import { instructionBars } from "./marks";

export type MarkRow = {
  y: number;
  /** 0..1 entrance (bars grow from the left). */
  appear: number;
  state: "pending" | "active" | "done";
};

export type InstructionMarksProps = {
  x: number;
  width: number;
  rows: readonly MarkRow[];
  seed?: number;
  barHeight?: number;
  glowFilter?: string;
  opacity?: number;
};

const STATE_COLOR = { pending: colors.muted, active: colors.amber, done: colors.cyan } as const;

/** Rows of abstract instruction marks (a dot plus rounded bars), each with a state colour. */
export const InstructionMarks: React.FC<InstructionMarksProps> = ({
  x, width, rows, seed = 1, barHeight = 16, glowFilter, opacity = 1,
}) => (
  <g opacity={opacity}>
    {rows.map((row, index) => {
      if (row.appear <= 0) return null;
      const color = STATE_COLOR[row.state];
      const bars = instructionBars(seed, index, width - 44);
      return (
        <g key={index} opacity={row.state === "pending" ? 0.55 * row.appear + 0.15 : row.appear}>
          {row.state === "active" && glowFilter ? (
            <rect x={x - 14} y={row.y - barHeight * 1.4} width={width + 28} height={barHeight * 2.8} rx={barHeight * 1.4}
              fill={colors.amber} opacity={0.22} filter={`url(#${glowFilter})`} />
          ) : null}
          <circle cx={x + 10} cy={row.y} r={row.state === "active" ? 11 : 8} fill={color} />
          {bars.map((bar, i) => (
            <rect key={i} x={x + 44 + bar.offset} y={row.y - barHeight / 2} width={Math.max(0, bar.length * row.appear)}
              height={barHeight} rx={barHeight / 2} fill={color} opacity={i === 0 ? 1 : 0.7} />
          ))}
        </g>
      );
    })}
  </g>
);
