import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import type { Scene } from "../../data/schema";
import { colors } from "../../design/tokens";
import {
  AnimatedText, Axes, Canvas, CoordinateGrid, GlowFilters, InstructionMarks, MovingMarker, TechLabel, TracedPath,
} from "../../graphics";
import { easings, envelope, mix, progress, stagger, wave } from "../../motion/easing";
import type { Point } from "../../motion/geometry";
import { beatText, localBeats } from "../../storyboard/beats";
import { FINAL_MARK_ROWS, MARKS } from "./scene02Config";
import { CORNERS, GRID, LABEL, MARK_CLUSTER, markerAt, routeProgress, sideProgress } from "./scene03Config";

const ID = "s03";

/**
 * Scene 03: instructions → the G-code label → an illustrative square route.
 * Beat 1 marks resolve into the label; beat 2 grid and four unnumbered corners;
 * beats 3–4 an amber marker traces the cyan square continuously, then it closes.
 */
export const Scene03Toolpath: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const beats = localBeats(scene); // The binding guarantees exactly four beats.
  const b1 = beats[0]!, b2 = beats[1]!, b3 = beats[2]!, b4 = beats[3]!;
  const duration = scene.end_frame - scene.start_frame;
  const s2 = frame - b2.start;
  const s3 = frame - b3.start;

  const exit = 1 - progress(frame, duration - 8, duration);

  // Beat 1: Scene 02's marks gather, then recede as the label resolves.
  const gather = progress(frame, 0, 26, easings.inOutCubic);
  const recede = progress(frame, 46, 74, easings.inCubic);
  const markRows = FINAL_MARK_ROWS.map((row, i) => {
    const clusterY = MARK_CLUSTER.top + (FINAL_MARK_ROWS.length - 1 - i) * MARK_CLUSTER.gap;
    const y = mix(mix(row.y, clusterY, gather), LABEL.centerTop + 80, recede * 0.5);
    return { y, appear: (1 - recede) * progress(frame, 0, 8), state: "done" as const };
  });
  const labelClock = frame - (b1.start + Math.round(b1.duration * 0.8));
  const toHeader = progress(s2, 4, 30, easings.inOutCubic);

  // Beat 2: grid, axes, corners, illustrative tag.
  const faintGrid = progress(frame, 8, 52, easings.outCubic);
  const gridDraw = progress(s2, 0, 34, easings.outCubic);
  const axesDraw = progress(s2, 8, 38, easings.outCubic);
  const cornerIn = CORNERS.map((_, i) => stagger(s2, 38, i, 11, 14, easings.outBack));

  // Beats 3–4: continuous route.
  const sides = sideProgress(frame, b3, b4);
  const traced = routeProgress(sides);
  const marker = markerAt(sides);
  const markerIn = progress(s3, 0, 9, easings.outBack);
  const closeAt = b4.start + b4.duration * 0.36;
  const emphasis = envelope(frame, closeAt, closeAt + 8, closeAt + 18, closeAt + 34);
  const closed = progress(frame, closeAt, closeAt + 10);
  const ghost = 0.32 * progress(s2, 78, 92) * (1 - closed);

  const cornerState = (i: number): CornerState => {
    if (s3 < 0) return "idle";
    if (i === 0) return sides[3] >= 1 ? "visited" : sides[3] > 0 ? "target" : "visited";
    const incoming = sides[i - 1]!;
    return incoming >= 1 ? "visited" : incoming > 0 ? "target" : "idle";
  };

  return (
    <AbsoluteFill style={{ opacity: exit }}>
      <Canvas>
        <defs><GlowFilters prefix={ID} /></defs>
        <CoordinateGrid {...GRID} draw={faintGrid} opacity={0.22 * (1 - gridDraw)} />
        <CoordinateGrid {...GRID} draw={gridDraw} majorEvery={2} opacity={0.85} />
        <Axes origin={{ x: GRID.x, y: GRID.y + GRID.height }} xLength={GRID.width + 30} yLength={GRID.height + 30}
          draw={axesDraw} labels={{ x: "X", y: "Y" }} />
        {/* Closed-square fill, faint after the emphasis. */}
        {closed > 0 ? (
          <path d={`M ${CORNERS.map((p) => `${p.x} ${p.y}`).join(" L ")} Z`} fill={colors.cyan}
            opacity={0.05 * closed + 0.12 * emphasis} />
        ) : null}
        <TracedPath points={CORNERS} progress={traced} closed color={colors.cyan} width={10} glowFilter={`${ID}-glow`}
          ghost={ghost} emphasis={emphasis} />
        {CORNERS.map((point, i) => (
          <Corner key={i} point={point} appear={cornerIn[i]!} state={cornerState(i)} frame={frame}
            burst={progress(frame, closeAt, closeAt + 18)} />
        ))}
        <MovingMarker point={marker} frame={frame} appear={markerIn} glowFilter={`${ID}-soft`}
          burst={s3 >= 0 && s3 < 16 ? progress(s3, 0, 16) : closed > 0 ? progress(frame, closeAt, closeAt + 16) : null} />
        <InstructionMarks x={mix(MARKS.x, MARK_CLUSTER.x, gather)} width={mix(MARKS.width, MARK_CLUSTER.width, gather)}
          rows={markRows} seed={2} />
      </Canvas>

      {/* "G-code": resolves at centre, then becomes the scene header. */}
      <div style={{ position: "absolute", left: 0, width: 1080, top: mix(LABEL.centerTop, LABEL.headerTop, toHeader),
        transform: `scale(${mix(1, LABEL.headerScale, toHeader)})`, transformOrigin: "540px 0" }}>
        <AnimatedText text={beatText(b1, 0)} frame={labelClock} fps={fps} top={0} size={LABEL.size} emphasis={0}
          underline={[10, 22]} />
      </div>
      <TechLabel text={beatText(b2, 0)} x={GRID.x + 24} y={GRID.y + 46} anchor="left" tone="illustrative"
        appear={progress(s2, 46, 60, easings.outCubic)} size={40} />
    </AbsoluteFill>
  );
};

type CornerState = "idle" | "target" | "visited";

/** An unnumbered corner point: dashed when idle, amber when targeted, cyan once visited. */
const Corner: React.FC<{ point: Point; appear: number; state: CornerState; frame: number; burst: number }> = ({
  point, appear, state, frame, burst,
}) => {
  if (appear <= 0) return null;
  const color = state === "target" ? colors.amber : state === "visited" ? colors.cyan : colors.text;
  const pulse = state === "target" ? 1 + 0.15 * wave(frame, 12) : 1;
  return (
    <g transform={`translate(${point.x} ${point.y}) scale(${appear})`}>
      {burst > 0 && burst < 1 ? (
        <circle r={24 + 60 * (1 - (1 - burst) ** 2)} fill="none" stroke={colors.cyan} strokeWidth={4 * (1 - burst) + 1}
          opacity={1 - burst} />
      ) : null}
      <circle r={26 * pulse} fill={colors.background} fillOpacity={0.7} stroke={color} strokeWidth={4}
        strokeDasharray={state === "idle" ? "7 7" : undefined} />
      <circle r={state === "idle" ? 7 : 10} fill={color} />
    </g>
  );
};
