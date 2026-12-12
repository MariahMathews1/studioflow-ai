import React from "react";
import { colors } from "../../design/tokens";
import { wave } from "../../motion/easing";

export type FilamentPrinterProps = {
  /** Top-left of the printer's bounding box and its size (frame proportions scale with it). */
  x: number; y: number; width: number; height: number;
  /** 0..1 line-art draw-on. */
  draw: number;
  frame: number;
  /** 0..1 horizontal hotend position along the gantry. */
  head?: number;
  idPrefix: string;
};

/**
 * A simplified, generic filament printer: frame, bed, gantry, hotend and a spool
 * feeding filament. Original line art in the Scene 01 style; it depicts no specific
 * machine, mechanism or dimensions.
 */
export const FilamentPrinter: React.FC<FilamentPrinterProps> = ({ x, y, width, height, draw, frame, head = 0.5, idPrefix }) => {
  const frameLeft = x + width * 0.08, frameRight = x + width * 0.82;
  const top = y + height * 0.12, bottom = y + height;
  const bedY = y + height * 0.8, bedLeft = frameLeft + width * 0.08, bedRight = frameRight - width * 0.08;
  const gantryY = y + height * 0.36;
  const hx = frameLeft + 40 + (frameRight - frameLeft - 80) * head;
  const nozzleTip = gantryY + height * 0.2;
  const spool = { x: x + width * 0.92, y: y + height * 0.14, r: width * 0.09 };
  const line = { stroke: colors.line, strokeWidth: 7, strokeLinecap: "round" as const, fill: "none",
    pathLength: 1, strokeDasharray: 1, strokeDashoffset: 1 - draw };
  const glow = 0.75 + 0.25 * wave(frame, 19);
  const parts = Math.min(1, Math.max(0, (draw - 0.35) / 0.65));
  return (
    <g>
      <defs>
        <linearGradient id={`${idPrefix}-bed`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={colors.surfaceRaised} />
          <stop offset="1" stopColor={colors.surface} />
        </linearGradient>
      </defs>
      <path d={`M ${frameLeft} ${bottom} L ${frameLeft} ${top} L ${frameRight} ${top} L ${frameRight} ${bottom}`} {...line} />
      <line x1={frameLeft - 26} y1={bottom} x2={frameRight + 26} y2={bottom} {...line} strokeWidth={9} />
      <g opacity={parts}>
        <rect x={bedLeft} y={bedY} width={bedRight - bedLeft} height={20} rx={7} fill={`url(#${idPrefix}-bed)`}
          stroke={colors.muted} strokeWidth={2} />
        <line x1={bedLeft + 8} y1={bedY + 2} x2={bedRight - 8} y2={bedY + 2} stroke={colors.cyan} strokeOpacity={0.35} strokeWidth={3} />
        <rect x={(bedLeft + bedRight) / 2 - 10} y={bedY + 20} width={20} height={bottom - bedY - 20} fill={colors.line} />
        <rect x={frameLeft} y={gantryY - 8} width={frameRight - frameLeft} height={16} rx={8} fill={colors.purple} opacity={0.85} />
        {/* Spool and filament path. */}
        <circle cx={spool.x} cy={spool.y} r={spool.r} fill={colors.surface} stroke={colors.purple} strokeWidth={5} />
        <circle cx={spool.x} cy={spool.y} r={spool.r * 0.62} fill="none" stroke={colors.purple} strokeOpacity={0.45} strokeWidth={3}
          strokeDasharray="5 8" transform={`rotate(${frame * 1.5} ${spool.x} ${spool.y})`} />
        <circle cx={spool.x} cy={spool.y} r={spool.r * 0.22} fill={colors.line} />
        <path d={`M ${spool.x - spool.r * 0.5} ${spool.y + spool.r * 0.8} Q ${spool.x - spool.r} ${gantryY - 120} ${hx} ${gantryY - 30}`}
          fill="none" stroke={colors.purple} strokeOpacity={0.7} strokeWidth={3} />
        {/* Hotend. */}
        <rect x={hx - 44} y={gantryY - 30} width={88} height={52} rx={11} fill={colors.surfaceRaised} stroke={colors.text}
          strokeOpacity={0.55} strokeWidth={3} />
        <rect x={hx - 26} y={gantryY + 22} width={52} height={34} rx={6} fill={colors.surface} stroke={colors.amber}
          strokeOpacity={0.7} strokeWidth={3} />
        <path d={`M ${hx - 15} ${gantryY + 56} L ${hx + 15} ${gantryY + 56} L ${hx} ${nozzleTip} Z`} fill={colors.amber} />
        <circle cx={hx} cy={nozzleTip} r={11} fill={colors.amber} opacity={0.5 * glow} />
        <circle cx={hx} cy={nozzleTip} r={4} fill="#FFF7E6" />
      </g>
    </g>
  );
};
