import React from "react";
import { colors } from "../design/tokens";
import { clamp } from "../motion/easing";
import { type Point, quadPoint } from "../motion/geometry";

export type ArrowProps = {
  from: Point; to: Point;
  /** Optional quadratic control point for a curved connector. */
  control?: Point;
  /** 0..1 draw-on progress; the head rides the drawn end. */
  progress: number;
  color?: string;
  width?: number;
  glowFilter?: string;
  /** 0..1 travelling pulse along the arrow (for "data flowing" connections); null for none. */
  pulse?: number | null;
};

/** Animated connector arrow (straight or curved) that draws itself on. */
export const Arrow: React.FC<ArrowProps> = ({
  from, to, control, progress, color = colors.cyan, width = 6, glowFilter, pulse = null,
}) => {
  const t = clamp(progress);
  if (t <= 0) return null;
  const c = control ?? { x: (from.x + to.x) / 2, y: (from.y + to.y) / 2 };
  const at = (s: number) => quadPoint(from, c, to, s);
  const steps = 32;
  const count = Math.max(2, Math.ceil(steps * t) + 1);
  const points = Array.from({ length: count }, (_, i) => at((t * i) / (count - 1)));
  const d = points.map((p, i) => `${i ? "L" : "M"} ${p.x.toFixed(2)} ${p.y.toFixed(2)}`).join(" ");
  const tip = at(t);
  const behind = at(Math.max(0, t - 0.02));
  const angle = Math.atan2(tip.y - behind.y, tip.x - behind.x);
  const size = 10 + width * 2;
  const wing = (sign: number) => ({
    x: tip.x - size * Math.cos(angle) + sign * size * 0.62 * Math.sin(angle),
    y: tip.y - size * Math.sin(angle) - sign * size * 0.62 * Math.cos(angle),
  });
  const a = wing(1), b = wing(-1);
  const pulsePoint = pulse === null ? null : at(clamp(pulse) * t);
  return (
    <g>
      {glowFilter ? <path d={d} fill="none" stroke={color} strokeWidth={width * 3} strokeOpacity={0.3}
        strokeLinecap="round" filter={`url(#${glowFilter})`} /> : null}
      <path d={d} fill="none" stroke={color} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" />
      <path d={`M ${a.x} ${a.y} L ${tip.x} ${tip.y} L ${b.x} ${b.y}`} fill="none" stroke={color} strokeWidth={width}
        strokeLinecap="round" strokeLinejoin="round" />
      {pulsePoint ? (
        <g>
          <circle cx={pulsePoint.x} cy={pulsePoint.y} r={16} fill={colors.text} opacity={0.35}
            filter={glowFilter ? `url(#${glowFilter})` : undefined} />
          <circle cx={pulsePoint.x} cy={pulsePoint.y} r={7} fill={colors.text} />
        </g>
      ) : null}
    </g>
  );
};
