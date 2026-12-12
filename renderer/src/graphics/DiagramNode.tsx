import React from "react";
import { colors, fontFamily } from "../design/tokens";
import type { Point } from "../motion/geometry";

export type DiagramNodeProps = {
  center: Point; width: number; height: number;
  /** 0..1 entrance (scale from 0.85 + fade). */
  appear: number;
  /** 0..1 activity highlight (accent border + glow). */
  active?: number;
  label?: string;
  labelSize?: number;
  /** "window" adds a title bar with three generic dots (software, not any specific product). */
  variant?: "plain" | "window";
  accent?: string;
  glowFilter?: string;
  children?: React.ReactNode;
};

/** A flow/diagram stage: a rounded block with a label and optional custom content. */
export const DiagramNode: React.FC<DiagramNodeProps> = ({
  center, width, height, appear, active = 0, label, labelSize = 52, variant = "plain", accent = colors.cyan,
  glowFilter, children,
}) => {
  const x = center.x - width / 2;
  const y = center.y - height / 2;
  const scale = 0.85 + 0.15 * appear;
  const bar = variant === "window" ? 40 : 0;
  return (
    <g opacity={appear} transform={`translate(${center.x} ${center.y}) scale(${scale}) translate(${-center.x} ${-center.y})`}>
      {glowFilter && active > 0 ? (
        <rect x={x} y={y} width={width} height={height} rx={26} fill="none" stroke={accent} strokeWidth={14}
          strokeOpacity={0.45 * active} filter={`url(#${glowFilter})`} />
      ) : null}
      <rect x={x} y={y} width={width} height={height} rx={26} fill={colors.surface}
        stroke={active > 0.01 ? accent : colors.line} strokeOpacity={0.5 + 0.5 * active} strokeWidth={3} />
      {variant === "window" ? (
        <g>
          <path d={`M ${x} ${y + bar} L ${x + width} ${y + bar}`} stroke={colors.line} strokeWidth={2} />
          {[0, 1, 2].map((i) => (
            <circle key={i} cx={x + 30 + i * 24} cy={y + bar / 2} r={7}
              fill={colors.muted} opacity={0.8} />
          ))}
        </g>
      ) : null}
      {children}
      {label ? (
        <text x={center.x} y={center.y + bar / 2} textAnchor="middle" dominantBaseline="central" fill={colors.text}
          fontFamily={fontFamily} fontSize={labelSize} fontWeight={700}>{label}</text>
      ) : null}
    </g>
  );
};
