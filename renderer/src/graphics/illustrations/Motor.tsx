import React from "react";
import { colors } from "../../design/tokens";
import type { Point } from "../../motion/geometry";

export type MotorProps = {
  center: Point;
  /** Housing width in px. */
  size: number;
  /** Shaft rotation in degrees (drive it in discrete steps for step motion). */
  angle: number;
  appear?: number;
  /** 0..1 glow when the motor is the active stage. */
  active?: number;
  /** Index of the lit tick on the face ring (null for none); ring has `ticks` marks. */
  litTick?: number | null;
  ticks?: number;
  glowFilter?: string;
};

/**
 * A generic, original motor icon (front view): square housing, mounting holes,
 * a tick ring and a rotating shaft with an indicator. Depicts no specific product.
 */
export const Motor: React.FC<MotorProps> = ({
  center, size, angle, appear = 1, active = 0, litTick = null, ticks = 12, glowFilter,
}) => {
  if (appear <= 0) return null;
  const h = size / 2;
  const face = size * 0.36;
  return (
    <g transform={`translate(${center.x} ${center.y}) scale(${0.85 + 0.15 * appear})`} opacity={appear}>
      {glowFilter && active > 0 ? <rect x={-h} y={-h} width={size} height={size} rx={size * 0.16} fill={colors.amber}
        opacity={0.35 * active} filter={`url(#${glowFilter})`} /> : null}
      <rect x={-h} y={-h} width={size} height={size} rx={size * 0.16} fill={colors.surfaceRaised}
        stroke={active > 0.05 ? colors.amber : colors.muted} strokeWidth={Math.max(3, size * 0.025)} />
      {[[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([sx, sy], i) => (
        <circle key={i} cx={sx! * h * 0.72} cy={sy! * h * 0.72} r={size * 0.045} fill={colors.background}
          stroke={colors.line} strokeWidth={2} />
      ))}
      <circle r={face} fill={colors.surface} stroke={colors.line} strokeWidth={Math.max(2, size * 0.02)} />
      {Array.from({ length: ticks }, (_, i) => {
        const a = (i / ticks) * Math.PI * 2 - Math.PI / 2;
        const lit = litTick !== null && i === ((litTick % ticks) + ticks) % ticks;
        return (
          <line key={i} x1={Math.cos(a) * face * 0.78} y1={Math.sin(a) * face * 0.78} x2={Math.cos(a) * face * 0.94}
            y2={Math.sin(a) * face * 0.94} stroke={lit ? colors.amber : colors.muted} strokeWidth={lit ? size * 0.03 : size * 0.016}
            strokeLinecap="round" />
        );
      })}
      <g transform={`rotate(${angle})`}>
        <circle r={face * 0.5} fill={colors.background} stroke={colors.cyan} strokeWidth={Math.max(3, size * 0.03)} />
        <line x1={0} y1={0} x2={0} y2={-face * 0.62} stroke={colors.cyan} strokeWidth={Math.max(4, size * 0.04)}
          strokeLinecap="round" />
        <circle r={face * 0.14} fill={colors.cyan} />
      </g>
    </g>
  );
};
