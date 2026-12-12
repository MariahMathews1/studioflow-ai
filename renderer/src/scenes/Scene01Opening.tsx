import React from "react";
import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { colors, typography } from "../design/tokens";
import type { Scene } from "../data/schema";
import { BED, CANDIDATES, TARGET_A, TARGET_B, TIMING, tipAt, trailPoints, type Point } from "./scene01Motion";

/**
 * Scene 01 — "Where to move?" An original, mechanism-neutral printer schematic:
 * a nozzle travels between illustrative points above a print bed, leaving a cyan trail.
 */
export const Scene01Opening: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame(); // Scene-local (the Sequence offsets it).
  const { fps } = useVideoConfig();
  const duration = scene.end_frame - scene.start_frame;
  const title = scene.beats[0]?.on_screen_text[0] ?? "Where to move?";

  const draw = interpolate(frame, [0, 16], [0, 1], { extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  const settle = spring({ frame, fps, config: { damping: 18, mass: 0.8 } });
  const exit = interpolate(frame, [duration - 9, duration], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  const tip = tipAt(frame);
  const gantryY = tip.y - 150;
  const trail = trailPoints(frame);

  return (
    <AbsoluteFill>
      <Backdrop frame={frame} />
      <AbsoluteFill style={{ opacity: exit }}>
        <Title text={title} frame={frame} fps={fps} />
        <svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{ position: "absolute" }}>
          <defs>
            <filter id="s01-glow" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="9" />
            </filter>
            <filter id="s01-soft" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="4" />
            </filter>
            <linearGradient id="s01-bed" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor={colors.surfaceRaised} />
              <stop offset="1" stopColor={colors.surface} />
            </linearGradient>
            <linearGradient id="s01-rail" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0" stopColor={colors.purple} stopOpacity="0.55" />
              <stop offset="0.5" stopColor={colors.purple} />
              <stop offset="1" stopColor={colors.purple} stopOpacity="0.55" />
            </linearGradient>
          </defs>
          <g transform={`translate(540 960) scale(${0.94 + 0.06 * settle}) translate(-540 -960)`}>
            <Frame draw={draw} />
            <Bed draw={draw} frame={frame} />
            <Candidates frame={frame} />
            <GuideArc frame={frame} />
            <Trail points={trail} />
            <Gantry y={gantryY} draw={draw} />
            <Hotend x={tip.x} gantryY={gantryY} frame={frame} />
            <Arrival frame={frame} />
          </g>
        </svg>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

const Backdrop: React.FC<{ frame: number }> = ({ frame }) => {
  const dots = interpolate(frame, [0, 18], [0, 0.55], { extrapolateRight: "clamp" });
  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(ellipse 85% 55% at 50% 48%, #16233D 0%, ${colors.background} 70%)`,
      }}
    >
      <svg width={1080} height={1920} style={{ position: "absolute", opacity: dots }}>
        <defs>
          <pattern id="s01-dots" width="44" height="44" patternUnits="userSpaceOnUse"
            patternTransform={`translate(0 ${-frame * 0.35})`}>
            <circle cx="22" cy="22" r="1.8" fill={colors.line} />
          </pattern>
        </defs>
        <rect width="1080" height="1920" fill="url(#s01-dots)" />
      </svg>
    </AbsoluteFill>
  );
};

const Title: React.FC<{ text: string; frame: number; fps: number }> = ({ text, frame, fps }) => {
  const words = text.split(" ");
  const underline = interpolate(frame, [22, 36], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic),
  });
  return (
    <div style={{ position: "absolute", top: 300, left: 72, width: 936, textAlign: "center" }}>
      <div style={{ display: "inline-flex", gap: 26, fontSize: typography.display.size,
        fontWeight: 700, letterSpacing: typography.display.letterSpacing, lineHeight: 1.05 }}>
        {words.map((word, index) => {
          const enter = spring({ frame: frame - 3 - index * 5, fps, config: { damping: 14, mass: 0.7 } });
          const last = index === words.length - 1;
          return (
            <span key={index} style={{
              position: "relative", display: "inline-block",
              color: last ? colors.cyan : colors.text,
              opacity: enter, transform: `translateY(${(1 - enter) * 48}px)`,
              textShadow: last ? `0 0 34px ${colors.cyan}66` : "0 6px 24px rgba(0,0,0,0.45)",
            }}>
              {word}
              {last ? (
                <span style={{ position: "absolute", left: 0, bottom: -14, height: 9, borderRadius: 5,
                  width: `${underline * 100}%`, background: colors.amber,
                  boxShadow: `0 0 18px ${colors.amber}99` }} />
              ) : null}
            </span>
          );
        })}
      </div>
    </div>
  );
};

const Frame: React.FC<{ draw: number }> = ({ draw }) => {
  const stroke = { stroke: colors.line, strokeWidth: 8, strokeLinecap: "round" as const, fill: "none",
    pathLength: 1, strokeDasharray: 1, strokeDashoffset: 1 - draw };
  return (
    <g>
      <line x1={170} y1={600} x2={170} y2={1190} {...stroke} />
      <line x1={910} y1={600} x2={910} y2={1190} {...stroke} />
      <line x1={140} y1={1190} x2={940} y2={1190} {...stroke} strokeWidth={10} />
    </g>
  );
};

const Bed: React.FC<{ draw: number; frame: number }> = ({ draw, frame }) => {
  const ticks = Array.from({ length: 11 }, (_, i) => BED.left + 30 + i * ((BED.right - BED.left - 60) / 10));
  const shimmer = interpolate(frame, [8, 40], [BED.left - 120, BED.right + 120], { extrapolateRight: "clamp" });
  return (
    <g opacity={draw}>
      <rect x={BED.left - 6} y={BED.top + BED.height} width={BED.right - BED.left + 12} height={58}
        rx={6} fill={colors.surface} opacity={0.55} />
      <rect x={BED.left} y={BED.top} width={BED.right - BED.left} height={BED.height} rx={8}
        fill="url(#s01-bed)" stroke={colors.muted} strokeWidth={2} />
      <line x1={BED.left + 8} y1={BED.top + 2} x2={BED.right - 8} y2={BED.top + 2}
        stroke={colors.cyan} strokeOpacity={0.35} strokeWidth={3} />
      <clipPath id="s01-bed-clip">
        <rect x={BED.left} y={BED.top} width={BED.right - BED.left} height={BED.height} rx={8} />
      </clipPath>
      <rect x={shimmer} y={BED.top} width={90} height={BED.height} fill={colors.text} opacity={0.08}
        clipPath="url(#s01-bed-clip)" />
      {ticks.map((x, i) => (
        <line key={i} x1={x} y1={BED.top + BED.height + 10} x2={x} y2={BED.top + BED.height + (i % 5 === 0 ? 34 : 22)}
          stroke={colors.muted} strokeWidth={3} strokeLinecap="round" opacity={0.7} />
      ))}
    </g>
  );
};

const Candidates: React.FC<{ frame: number }> = ({ frame }) => (
  <g>
    {CANDIDATES.map((point, index) => {
      const appear = interpolate(frame, [6 + index * 2.5, 14 + index * 2.5], [0, 1], {
        extrapolateLeft: "clamp", extrapolateRight: "clamp",
      });
      const isA = point === TARGET_A;
      const isB = point === TARGET_B;
      const reached = (isA && frame >= TIMING.moveToA[1]) || (isB && frame >= TIMING.moveToB[1]);
      const dim = !isA && !isB ? interpolate(frame, [74, 90], [1, 0.35], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) : 1;
      const pulse = 1 + 0.12 * Math.sin((frame + index * 7) / 4);
      const color = reached ? colors.cyan : colors.muted;
      return (
        <g key={index} opacity={appear * dim} transform={`translate(${point.x} ${point.y})`}>
          <circle r={18 * pulse} fill="none" stroke={color} strokeWidth={3} strokeDasharray={reached ? "none" : "6 7"} />
          <line x1={-30} x2={-22} y1={0} y2={0} stroke={color} strokeWidth={3} strokeLinecap="round" />
          <line x1={22} x2={30} y1={0} y2={0} stroke={color} strokeWidth={3} strokeLinecap="round" />
          <line y1={-30} y2={-22} x1={0} x2={0} stroke={color} strokeWidth={3} strokeLinecap="round" />
          <line y1={22} y2={30} x1={0} x2={0} stroke={color} strokeWidth={3} strokeLinecap="round" />
          <circle r={reached ? 6 : 4} fill={color} />
        </g>
      );
    })}
  </g>
);

const GuideArc: React.FC<{ frame: number }> = ({ frame }) => {
  const reveal = interpolate(frame, [38, 48], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const fade = interpolate(frame, [70, 86], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <path d={`M ${TARGET_A.x} ${TARGET_A.y} Q 560 820 ${TARGET_B.x} ${TARGET_B.y}`} fill="none"
      stroke={colors.purple} strokeWidth={3} strokeDasharray="4 14" strokeLinecap="round"
      opacity={0.75 * reveal * fade} />
  );
};

const Trail: React.FC<{ points: Point[] }> = ({ points }) => {
  if (points.length < 2) return null;
  const d = points.map((p, i) => `${i ? "L" : "M"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ");
  const segments = points.slice(1).map((p, i) => {
    const t = (i + 1) / (points.length - 1);
    const q = points[i]!;
    return (
      <line key={i} x1={q.x} y1={q.y} x2={p.x} y2={p.y} stroke={colors.cyan}
        strokeWidth={3 + 9 * t} strokeOpacity={t ** 1.4} strokeLinecap="round" />
    );
  });
  return (
    <g>
      <path d={d} fill="none" stroke={colors.cyan} strokeWidth={22} strokeOpacity={0.35}
        strokeLinecap="round" strokeLinejoin="round" filter="url(#s01-glow)" />
      {segments}
    </g>
  );
};

const Gantry: React.FC<{ y: number; draw: number }> = ({ y, draw }) => (
  <g opacity={draw}>
    <rect x={170} y={y - 9} width={740} height={18} rx={9} fill="url(#s01-rail)" />
    <rect x={150} y={y - 22} width={40} height={44} rx={8} fill={colors.surfaceRaised} stroke={colors.line} strokeWidth={3} />
    <rect x={890} y={y - 22} width={40} height={44} rx={8} fill={colors.surfaceRaised} stroke={colors.line} strokeWidth={3} />
  </g>
);

const Hotend: React.FC<{ x: number; gantryY: number; frame: number }> = ({ x, gantryY, frame }) => {
  const glow = 0.75 + 0.25 * Math.sin(frame / 3);
  const tipY = gantryY + 150;
  return (
    <g>
      <rect x={x - 66} y={gantryY - 34} width={132} height={68} rx={14} fill={colors.surfaceRaised}
        stroke={colors.text} strokeOpacity={0.55} strokeWidth={3} />
      <rect x={x - 44} y={gantryY - 12} width={88} height={8} rx={4} fill={colors.purple} opacity={0.8} />
      <rect x={x - 12} y={gantryY + 34} width={24} height={20} fill={colors.line} />
      <rect x={x - 40} y={gantryY + 54} width={80} height={52} rx={8} fill={colors.surface}
        stroke={colors.amber} strokeOpacity={0.7} strokeWidth={3} />
      <path d={`M ${x - 22} ${gantryY + 106} L ${x + 22} ${gantryY + 106} L ${x} ${tipY} Z`} fill={colors.amber} />
      <circle cx={x} cy={tipY} r={16} fill={colors.amber} opacity={0.55 * glow} filter="url(#s01-soft)" />
      <circle cx={x} cy={tipY} r={5} fill="#FFF7E6" />
    </g>
  );
};

const Arrival: React.FC<{ frame: number }> = ({ frame }) => {
  const rings = [
    { at: TIMING.moveToA[1], point: TARGET_A },
    { at: TIMING.moveToB[1], point: TARGET_B },
  ];
  return (
    <g>
      {rings.map(({ at, point }, i) => {
        const t = interpolate(frame, [at, at + 16], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
        if (t <= 0 || t >= 1) return null;
        return (
          <circle key={i} cx={point.x} cy={point.y} r={10 + 70 * Easing.out(Easing.quad)(t)} fill="none"
            stroke={colors.cyan} strokeWidth={4 * (1 - t) + 1} opacity={1 - t} />
        );
      })}
    </g>
  );
};
