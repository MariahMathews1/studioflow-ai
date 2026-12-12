import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import type { Scene } from "../../data/schema";
import { colors, fontFamily } from "../../design/tokens";
import {
  AnimatedText, Arrow, Canvas, CoordinateGrid, DiagramNode, GlowFilters, IllustrationPanel, InstructionMarks, MotionGraph,
  MovingMarker, TechLabel,
} from "../../graphics";
import { easings, envelope, mix, progress, stagger, wave } from "../../motion/easing";
import { beatText, localBeats } from "../../storyboard/beats";
import {
  FIRMWARE, GRAPH, HEIGHT_T, LEGEND_Y, MOVE, MOVE_GRID, PROFILE, QUEUE, SLOPE_SPAN, STEPS, moveAt, queueSlotY,
} from "./scene05Config";

const ID = "s05";

/**
 * Scene 05 (Marlin example): an instruction enters the firmware, joins a move queue
 * and one linear move is executed. Both axes reach their targets together, with
 * distance following an illustrative speed profile. The same profile is then
 * graphed: speed as the curve's height, acceleration as the slope of its rising part.
 */
export const Scene05Firmware: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const beats = localBeats(scene); // The binding guarantees exactly six beats.
  const b1 = beats[0]!, b2 = beats[1]!, b3 = beats[2]!, b4 = beats[3]!, b5 = beats[4]!, b6 = beats[5]!;
  const duration = scene.end_frame - scene.start_frame;
  const s2 = frame - b2.start, s3 = frame - b3.start, s4 = frame - b4.start, s5 = frame - b5.start, s6 = frame - b6.start;

  const enter = progress(frame, 0, 14, easings.outCubic); // slide_up transition in
  const exit = progress(frame, duration - 8, duration); // crossfade into Scene 06

  // Beats 1–2: firmware and queue.
  const flowOut = progress(s3, 0, 14, easings.inCubic);
  const blockIn = progress(frame, 2, 18, easings.outCubic);
  const cardTravel = progress(frame, 10, 38, easings.inOutCubic);
  const absorbed = progress(frame, 34, 42);
  const blockActive = envelope(frame, 34, 40, 50, 64) + (s2 >= 0 ? envelope(s2, 24, 30, 40, 50) : 0);
  const outArrow = progress(frame, 44, 62, easings.outCubic);
  const outPulse = frame >= 56 && frame <= 78 ? progress(frame, 56, 78, easings.inOutSine) : null;
  const queueIn = progress(s2, 0, 14, easings.outCubic);
  const newCard = progress(s2, 28, 50, easings.inOutCubic);
  const execute = progress(s2, 58, 70, easings.outCubic);

  // Beat 3: coordinated move.
  const gridIn = progress(s3, 0, 16, easings.outCubic) * (1 - progress(s4, 0, 10, easings.inCubic));
  const pointsIn = progress(s3, 8, 20, easings.outBack);
  const moveU = progress(s3, 22, 58);
  const arrived = progress(s3, 58, 62);
  const marker = moveAt(moveU).point;

  // Beats 4–6: graph.
  const graphIn = progress(s4, 4, 18, easings.outCubic);
  const curveDraw = progress(s4, 12, 50, easings.linear);
  const heightAmount = s5 < 0 ? 0
    : progress(s5, 2, 22, easings.outCubic) * (1 - 0.6 * progress(s5, 34, 42)) * (1 - progress(s6, 0, 10));
  const slopeAmount = s5 < 0 ? 0 : progress(s5, 36, 66, easings.inOutCubic) * (1 - 0.5 * progress(s6, 0, 10));
  const traceT = PROFILE.accelEnd * progress(s6, 8, 56, easings.inOutSine);
  const stepAmounts = STEPS.map(([t0, t1]) => (s6 < 0 ? 0 : progress(traceT, t0, t1)));

  const marlin = beatText(b2, 0);
  const marlinIn = progress(s2, 0, 12, easings.outCubic);

  return (
    <AbsoluteFill style={{ opacity: enter * (1 - exit), transform: `translateY(${(1 - enter) * 140}px)` }}>
      <Canvas>
        <defs><GlowFilters prefix={ID} /></defs>

        {/* Beats 1–2: firmware block, incoming instruction, queue. */}
        {flowOut < 1 ? (
          <g opacity={1 - flowOut} transform={`translate(0 ${-50 * flowOut})`}>
            <Arrow from={{ x: FIRMWARE.center.x, y: FIRMWARE.center.y + FIRMWARE.height / 2 + 12 }}
              to={{ x: FIRMWARE.center.x, y: queueSlotY(QUEUE.slots - 1) - 70 }} progress={outArrow}
              glowFilter={`${ID}-soft`} pulse={outPulse} />
            <DiagramNode center={FIRMWARE.center} width={FIRMWARE.width} height={FIRMWARE.height} appear={blockIn}
              active={Math.min(1, blockActive)} label={beatText(b1, 0)} labelSize={64} glowFilter={`${ID}-glow`}>
              <ChipPins appear={blockIn} />
            </DiagramNode>
            {absorbed < 1 ? (
              <InstructionCard center={{ x: mix(-220, FIRMWARE.center.x, cardTravel), y: FIRMWARE.center.y }}
                scale={1 - 0.6 * absorbed} opacity={1 - absorbed} state="done" />
            ) : null}
            {s2 >= 0 ? (
              <g>
                <IllustrationPanel x={QUEUE.x - 30} y={queueSlotY(QUEUE.slots - 1) - 60} width={QUEUE.width + 60}
                  height={QUEUE.firstY - queueSlotY(QUEUE.slots - 1) + 120} appear={queueIn} />
                {[0, 1, 2].map((slot) => (
                  <InstructionCard key={slot} center={{ x: 540, y: queueSlotY(slot) }} wide
                    scale={1} opacity={stagger(s2, 4, slot, 5, 10)} state={slot === 0 && execute > 0 ? "active" : "pending"}
                    glow={slot === 0 ? execute : 0} seed={slot + 3} />
                ))}
                {newCard > 0 ? (
                  <InstructionCard center={{ x: 540, y: mix(FIRMWARE.center.y + 120, queueSlotY(3), newCard) }} wide
                    scale={1} opacity={Math.min(1, newCard * 2)} state="pending" seed={9} />
                ) : null}
              </g>
            ) : null}
          </g>
        ) : null}

        {/* Beat 3: the executed move on an illustrative X-Y grid. */}
        {gridIn > 0 ? (
          <g opacity={gridIn}>
            <CoordinateGrid {...MOVE_GRID} draw={gridIn} majorEvery={2} opacity={0.8} />
            <AxisTrack axis="x" from={MOVE.start.x} to={marker.x} target={MOVE.target.x} arrived={arrived} frame={s3} />
            <AxisTrack axis="y" from={MOVE.start.y} to={marker.y} target={MOVE.target.y} arrived={arrived} frame={s3} />
            <line x1={MOVE.start.x} y1={MOVE.start.y} x2={MOVE.target.x} y2={MOVE.target.y} stroke={colors.cyan}
              strokeWidth={3} strokeDasharray="6 12" opacity={0.6 * pointsIn} />
            <line x1={MOVE.start.x} y1={MOVE.start.y} x2={marker.x} y2={marker.y} stroke={colors.cyan} strokeWidth={10}
              strokeLinecap="round" />
            {/* Projection guides from the marker to both axes. */}
            <g stroke={colors.text} strokeWidth={3} strokeDasharray="4 10" opacity={0.5 * pointsIn}>
              <line x1={marker.x} y1={marker.y} x2={marker.x} y2={MOVE_GRID.y + MOVE_GRID.height} />
              <line x1={marker.x} y1={marker.y} x2={MOVE_GRID.x} y2={marker.y} />
            </g>
            <TargetMark point={MOVE.target} appear={pointsIn} reached={arrived} />
            <MovingMarker point={marker} frame={frame} appear={pointsIn} glowFilter={`${ID}-soft`}
              burst={arrived > 0 ? progress(s3, 60, 76) : null} />
          </g>
        ) : null}

        {/* Beats 4–6: one illustrative speed profile, read three ways. */}
        {graphIn > 0 ? (
          <MotionGraph box={GRAPH} curve={PROFILE.speed} axes={graphIn} draw={curveDraw} xLabel={beatText(b4, 2)}
            yLabel={beatText(b4, 1)} glowFilter={`${ID}-glow`}
            dim={s6 >= 0 ? 0.5 * progress(s6, 0, 10) : 0}
            height={heightAmount > 0 ? { t: HEIGHT_T, amount: heightAmount } : null}
            slopes={[
              { ...SLOPE_SPAN, amount: slopeAmount },
              ...STEPS.map(([t0, t1], i) => ({ t0, t1, amount: stepAmounts[i]! })),
            ]}
            trace={s6 >= 0 ? { t0: 0, t: Math.max(0.0001, traceT), amount: progress(s6, 4, 12) } : null} />
        ) : null}
      </Canvas>

      {marlinIn > 0 ? <TechLabel text={marlin} x={72} y={262} anchor="left" tone="source" size={40} appear={marlinIn} /> : null}
      {/* Beat 2 label. */}
      <TechLabel text={beatText(b2, 1)} x={QUEUE.x - 30} y={queueSlotY(QUEUE.slots - 1) - 60} anchor="left" tone="neutral"
        size={40} appear={progress(s2, 8, 20, easings.outCubic) * (1 - flowOut)} />
      {/* Beat 3 label: appears as both axes arrive. */}
      <TechLabel text={beatText(b3, 1)} x={1008} y={380} anchor="right" tone="cyan" size={44}
        appear={progress(s3, 56, 66, easings.outCubic) * (1 - progress(s4, 0, 8))} />
      {/* Beats 4–6: explicit illustrative qualifier and legend. */}
      <TechLabel text="Illustrative curve" x={1008} y={380} anchor="right" tone="illustrative" size={36}
        appear={progress(s4, 10, 22, easings.outCubic)} />
      {s5 >= 0 && s6 < 0 ? (
        <Legend y={LEGEND_Y} speed={beatText(b5, 0)} acceleration={beatText(b5, 1)}
          speedOn={progress(s5, 2, 12) * (1 - 0.5 * progress(s5, 34, 42))} accelOn={progress(s5, 36, 48)} />
      ) : null}
      {s6 >= 0 ? (
        <AnimatedText text={beatText(b6, 0)} frame={s6} fps={fps} top={LEGEND_Y - 58} size={72} emphasis={null}
          underline={null} />
      ) : null}
      {s6 >= 0 ? (
        <TechLabel text={beatText(b6, 1)} x={GRAPH.x + GRAPH.width * 0.3 + 60} y={GRAPH.y + 150} anchor="left" tone="amber"
          size={44} appear={progress(s6, 18, 30, easings.outCubic)} />
      ) : null}
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ parts */

const ChipPins: React.FC<{ appear: number }> = ({ appear }) => {
  const { center, width, height } = FIRMWARE;
  const pins = Array.from({ length: 7 }, (_, i) => center.x - width / 2 + 70 + (i * (width - 140)) / 6);
  return (
    <g stroke={colors.muted} strokeWidth={6} strokeLinecap="round" opacity={0.7 * appear}>
      {pins.map((x) => (
        <g key={x}>
          <line x1={x} y1={center.y - height / 2 - 20} x2={x} y2={center.y - height / 2 - 4} />
          <line x1={x} y1={center.y + height / 2 + 4} x2={x} y2={center.y + height / 2 + 20} />
        </g>
      ))}
    </g>
  );
};

/** An abstract move instruction: a card holding one row of instruction marks. */
const InstructionCard: React.FC<{
  center: { x: number; y: number }; scale: number; opacity: number; state: "pending" | "active" | "done";
  glow?: number; wide?: boolean; seed?: number;
}> = ({ center, scale, opacity, state, glow = 0, wide = false, seed = 1 }) => {
  if (opacity <= 0) return null;
  const width = wide ? QUEUE.width : 300;
  const height = QUEUE.cardHeight;
  const stroke = state === "active" ? colors.amber : state === "done" ? colors.cyan : colors.line;
  return (
    <g opacity={opacity} transform={`translate(${center.x} ${center.y}) scale(${scale})`}>
      {glow > 0 ? <rect x={-width / 2} y={-height / 2} width={width} height={height} rx={20} fill={colors.amber}
        opacity={0.35 * glow} filter={`url(#${ID}-glow)`} /> : null}
      <rect x={-width / 2} y={-height / 2} width={width} height={height} rx={20} fill={colors.surface} stroke={stroke}
        strokeWidth={3} />
      <InstructionMarks x={-width / 2 + 30} width={width - 140} seed={seed}
        rows={[{ y: 0, appear: 1, state: state === "pending" ? "pending" : state }]} />
      {state === "active" ? (
        <path d={`M ${width / 2 - 70} -18 L ${width / 2 - 38} 0 L ${width / 2 - 70} 18 Z`} fill={colors.amber} />
      ) : null}
    </g>
  );
};

/** Projection indicator on one axis: a filled bar from start to the current value and the target tick. */
const AxisTrack: React.FC<{ axis: "x" | "y"; from: number; to: number; target: number; arrived: number; frame: number }> = ({
  axis, from, to, target, arrived, frame,
}) => {
  const color = axis === "x" ? colors.cyan : colors.purple;
  const base = axis === "x" ? MOVE_GRID.y + MOVE_GRID.height + 46 : MOVE_GRID.x - 46;
  const glow = arrived > 0 ? 0.6 + 0.4 * wave(frame, 10) : 0;
  const bar = axis === "x"
    ? <line x1={from} y1={base} x2={to} y2={base} stroke={color} strokeWidth={14} strokeLinecap="round" />
    : <line x1={base} y1={from} x2={base} y2={to} stroke={color} strokeWidth={14} strokeLinecap="round" />;
  const tick = axis === "x"
    ? { x1: target, y1: base - 30, x2: target, y2: base + 30 }
    : { x1: base - 30, y1: target, x2: base + 30, y2: target };
  const labelPos = axis === "x" ? { x: MOVE_GRID.x + MOVE_GRID.width + 24, y: base + 16 } : { x: base - 12, y: MOVE_GRID.y - 26 };
  return (
    <g>
      {axis === "x"
        ? <line x1={MOVE_GRID.x} y1={base} x2={MOVE_GRID.x + MOVE_GRID.width} y2={base} stroke={colors.line} strokeWidth={6} strokeLinecap="round" />
        : <line x1={base} y1={MOVE_GRID.y} x2={base} y2={MOVE_GRID.y + MOVE_GRID.height} stroke={colors.line} strokeWidth={6} strokeLinecap="round" />}
      {bar}
      <line {...tick} stroke={arrived > 0 ? color : colors.text} strokeWidth={arrived > 0 ? 9 : 5} strokeLinecap="round"
        strokeDasharray={arrived > 0 ? undefined : "6 8"} />
      {glow > 0 ? <circle cx={axis === "x" ? target : base} cy={axis === "x" ? base : target} r={22} fill={color}
        opacity={0.4 * glow} filter={`url(#${ID}-soft)`} /> : null}
      <text x={labelPos.x} y={labelPos.y} textAnchor={axis === "x" ? "start" : "middle"} fontFamily={fontFamily}
        fontWeight={700} fontSize={48} fill={color}>{axis.toUpperCase()}</text>
    </g>
  );
};

const TargetMark: React.FC<{ point: { x: number; y: number }; appear: number; reached: number }> = ({ point, appear, reached }) => (
  <g transform={`translate(${point.x} ${point.y}) scale(${appear})`} opacity={appear} stroke={reached > 0 ? colors.cyan : colors.text}
    strokeWidth={4} fill="none" strokeLinecap="round">
    <circle r={24} strokeDasharray={reached > 0 ? undefined : "7 7"} />
    <line x1={-38} x2={-28} y1={0} y2={0} /><line x1={28} x2={38} y1={0} y2={0} />
    <line y1={-38} y2={-28} x1={0} x2={0} /><line y1={28} y2={38} x1={0} x2={0} />
  </g>
);

const Legend: React.FC<{ y: number; speed: string; acceleration: string; speedOn: number; accelOn: number }> = ({
  y, speed, acceleration, speedOn, accelOn,
}) => {
  const item = (text: string, color: string, on: number, icon: React.ReactNode) => (
    <div style={{ display: "flex", alignItems: "center", gap: 16, opacity: 0.35 + 0.65 * on,
      transform: `scale(${0.94 + 0.06 * on})` }}>
      <svg width={56} height={56} viewBox="0 0 56 56">{icon}</svg>
      <span style={{ fontSize: 48, fontWeight: 700, color }}>{text}</span>
    </div>
  );
  return (
    <div style={{ position: "absolute", left: 72, width: 936, top: y - 36, display: "flex", justifyContent: "center",
      gap: 64 }}>
      {item(speed, colors.cyan, speedOn,
        <><line x1={28} y1={50} x2={28} y2={8} stroke={colors.cyan} strokeWidth={8} strokeLinecap="round" /></>)}
      {item(acceleration, colors.amber, accelOn,
        <><path d="M 6 48 L 50 10 L 50 48 Z" fill={colors.amber} opacity={0.3} />
          <line x1={6} y1={48} x2={50} y2={10} stroke={colors.amber} strokeWidth={7} strokeLinecap="round" /></>)}
    </div>
  );
};
