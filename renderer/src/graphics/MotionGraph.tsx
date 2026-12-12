import React from "react";
import { colors, fontFamily } from "../design/tokens";
import { clamp } from "../motion/easing";
import type { Point } from "../motion/geometry";

export type GraphBox = { x: number; y: number; width: number; height: number };

/** Screen point of normalized (t, value) inside the plot box (origin bottom-left). */
export const graphPoint = (box: GraphBox, t: number, value: number): Point =>
  ({ x: box.x + clamp(t) * box.width, y: box.y + box.height - value * box.height });

const curvePath = (box: GraphBox, curve: (t: number) => number, t0: number, t1: number, samples: number) => {
  const n = Math.max(2, Math.ceil(samples * Math.max(0, t1 - t0)) + 1);
  return Array.from({ length: n }, (_, i) => {
    const t = t0 + ((t1 - t0) * i) / (n - 1);
    const p = graphPoint(box, t, curve(t));
    return `${i ? "L" : "M"} ${p.x.toFixed(2)} ${p.y.toFixed(2)}`;
  }).join(" ");
};

export type MotionGraphProps = {
  box: GraphBox;
  /** Normalized curve value (0..1) over normalized time. */
  curve: (t: number) => number;
  /** 0..1 axes draw-on. */
  axes: number;
  /** Fraction of time drawn (curve draws left to right). */
  draw: number;
  xLabel: string;
  yLabel: string;
  color?: string;
  glowFilter?: string;
  /** Vertical "value" bar at time t, 0..1 emphasis; label shown beside it. */
  height?: { t: number; amount: number; label?: string } | null;
  /** Rise/run triangles on [t0, t1] with emphasis 0..1 (slope = rate of change). */
  slopes?: readonly { t0: number; t1: number; amount: number; label?: string; sublabel?: string }[];
  /** Highlight the curve between t0 and t (a trace in progress) with a point at t. */
  trace?: { t0: number; t: number; amount: number } | null;
  /** Dim the base curve (0..1) to focus overlays. */
  dim?: number;
};

/**
 * A simple plot such as speed over time: axes with word labels (no numbers), a curve
 * drawn by time, and overlays that read the SAME curve: value as height, slope as a
 * rise/run triangle, and a tracing point.
 */
export const MotionGraph: React.FC<MotionGraphProps> = ({
  box, curve, axes, draw, xLabel, yLabel, color = colors.cyan, glowFilter, height = null, slopes = [], trace = null,
  dim = 0,
}) => {
  const origin = { x: box.x, y: box.y + box.height };
  const axisColor = colors.muted;
  const xEnd = origin.x + (box.width + 40) * axes;
  const yEnd = origin.y - (box.height + 50) * axes;
  const showHeads = clamp((axes - 0.85) / 0.15);
  return (
    <g>
      <g stroke={axisColor} strokeWidth={5} strokeLinecap="round" strokeLinejoin="round" fill="none">
        <line x1={origin.x} y1={origin.y} x2={xEnd} y2={origin.y} />
        <line x1={origin.x} y1={origin.y} x2={origin.x} y2={yEnd} />
        <g opacity={showHeads}>
          <path d={`M ${xEnd - 20} ${origin.y - 12} L ${xEnd} ${origin.y} L ${xEnd - 20} ${origin.y + 12}`} />
          <path d={`M ${origin.x - 12} ${yEnd + 20} L ${origin.x} ${yEnd} L ${origin.x + 12} ${yEnd + 20}`} />
        </g>
      </g>
      <g opacity={showHeads} fontFamily={fontFamily} fontWeight={700} fontSize={46} fill={colors.text}>
        <text x={xEnd} y={origin.y + 64} textAnchor="end">{xLabel}</text>
        <text x={origin.x + 22} y={yEnd + 14}>{yLabel}</text>
      </g>
      {draw > 0 ? (
        <g opacity={1 - 0.55 * dim}>
          {glowFilter ? <path d={curvePath(box, curve, 0, draw, 160)} fill="none" stroke={color} strokeWidth={22}
            strokeOpacity={0.3} strokeLinejoin="round" strokeLinecap="round" filter={`url(#${glowFilter})`} /> : null}
          <path d={curvePath(box, curve, 0, draw, 160)} fill="none" stroke={color} strokeWidth={9}
            strokeLinejoin="round" strokeLinecap="round" />
        </g>
      ) : null}
      {height && height.amount > 0 ? <HeightBar box={box} curve={curve} {...height} /> : null}
      {slopes.map((slope, i) => slope.amount > 0 ? <SlopeTriangle key={i} box={box} curve={curve} {...slope} /> : null)}
      {trace && trace.amount > 0 ? <Trace box={box} curve={curve} glowFilter={glowFilter} {...trace} /> : null}
    </g>
  );
};

const HeightBar: React.FC<{ box: GraphBox; curve: (t: number) => number; t: number; amount: number; label?: string }> = ({
  box, curve, t, amount, label,
}) => {
  const top = graphPoint(box, t, curve(t));
  const base = graphPoint(box, t, 0);
  const y = base.y + (top.y - base.y) * clamp(amount * 1.4);
  return (
    <g opacity={clamp(amount * 2)}>
      <rect x={top.x - 16} y={y} width={32} height={base.y - y} rx={10} fill={colors.cyan} opacity={0.25} />
      <line x1={top.x} y1={base.y} x2={top.x} y2={y} stroke={colors.cyan} strokeWidth={6} strokeLinecap="round" />
      <circle cx={top.x} cy={top.y} r={14} fill={colors.cyan} opacity={clamp(amount * 1.4 - 0.4)} />
      {label ? <text x={top.x + 30} y={(base.y + top.y) / 2 + 16} fill={colors.cyan} fontFamily={fontFamily} fontWeight={700}
        fontSize={48}>{label}</text> : null}
    </g>
  );
};

const SlopeTriangle: React.FC<{
  box: GraphBox; curve: (t: number) => number; t0: number; t1: number; amount: number; label?: string; sublabel?: string;
}> = ({ box, curve, t0, t1, amount, label, sublabel }) => {
  const p0 = graphPoint(box, t0, curve(t0));
  const p1 = graphPoint(box, t1, curve(t1));
  const corner = { x: p1.x, y: p0.y };
  const run = clamp(amount * 2);
  const rise = clamp(amount * 2 - 1);
  return (
    <g>
      <path d={`M ${p0.x} ${p0.y} L ${p1.x} ${p1.y} L ${corner.x} ${corner.y} Z`} fill={colors.amber} opacity={0.14 * rise} />
      <line x1={p0.x} y1={p0.y} x2={p0.x + (corner.x - p0.x) * run} y2={p0.y} stroke={colors.amber} strokeWidth={5}
        strokeDasharray="10 10" strokeLinecap="round" />
      <line x1={corner.x} y1={corner.y} x2={corner.x} y2={corner.y + (p1.y - corner.y) * rise} stroke={colors.amber}
        strokeWidth={6} strokeLinecap="round" />
      <line x1={p0.x} y1={p0.y} x2={p1.x} y2={p1.y} stroke={colors.amber} strokeWidth={12} strokeLinecap="round" opacity={rise} />
      {label ? (
        <g opacity={rise} fontFamily={fontFamily}>
          <text x={corner.x + 28} y={(corner.y + p1.y) / 2 + 6} fill={colors.amber} fontWeight={700} fontSize={48}>{label}</text>
          {sublabel ? <text x={corner.x + 28} y={(corner.y + p1.y) / 2 + 58} fill={colors.text} fontWeight={600}
            fontSize={40}>{sublabel}</text> : null}
        </g>
      ) : null}
    </g>
  );
};

const Trace: React.FC<{ box: GraphBox; curve: (t: number) => number; t0: number; t: number; amount: number; glowFilter?: string }> = ({
  box, curve, t0, t, amount, glowFilter,
}) => {
  const tip = graphPoint(box, t, curve(t));
  const base = graphPoint(box, t, 0);
  return (
    <g opacity={amount}>
      <line x1={tip.x} y1={base.y} x2={tip.x} y2={tip.y} stroke={colors.cyan} strokeWidth={5} strokeDasharray="4 10"
        strokeLinecap="round" opacity={0.8} />
      {t > t0 ? <path d={curvePath(box, curve, t0, t, 120)} fill="none" stroke={colors.amber} strokeWidth={14}
        strokeLinecap="round" strokeLinejoin="round" /> : null}
      <circle cx={tip.x} cy={tip.y} r={30} fill={colors.amber} opacity={0.35} filter={glowFilter ? `url(#${glowFilter})` : undefined} />
      <circle cx={tip.x} cy={tip.y} r={15} fill={colors.amber} />
      <circle cx={tip.x} cy={tip.y} r={6} fill="#FFF7E6" />
    </g>
  );
};
