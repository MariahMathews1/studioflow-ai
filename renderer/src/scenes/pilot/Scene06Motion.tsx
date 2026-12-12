import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import type { Scene } from "../../data/schema";
import { colors, fontFamily } from "../../design/tokens";
import {
  AnimatedText, Arrow, Canvas, DiagramNode, FilamentPrinter, GlowFilters, InstructionMarks, IsoLathe, LayerStack,
  MechanicalIllustration, Motor, TechLabel, TimingTicks, layersFromProfile,
} from "../../graphics";
import { clamp, easings, envelope, progress, stagger } from "../../motion/easing";
import { beatText, localBeats } from "../../storyboard/beats";
import { LAYER_COUNT, MODEL, modelProfile } from "./scene02Config";
import {
  CALC, CHAIN, INPUTS, MACHINES, MOTOR, OUTPUT_LABEL_Y, POSITION_TRACK, TICKS, stepPosition,
} from "./scene06Config";

const ID = "s06";

/** "Commands → Motor motion" → "Motor motion". */
const after = (text: string) => text.split("→").map((s) => s.trim()).filter(Boolean).pop() ?? text;

/**
 * Scene 06 (Klipper example): coordinates and hardware details feed a calculation
 * that yields stepper positions and step timing (a generic motor steps once per tick).
 * Two generic machines then trace different paths, and the video closes on the
 * chain Model → Layers → Commands → Motor motion, reusing the scene artwork.
 */
export const Scene06Motion: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const beats = localBeats(scene); // The binding guarantees exactly five beats.
  const b1 = beats[0]!, b2 = beats[1]!, b3 = beats[2]!, b4 = beats[3]!, b5 = beats[4]!;
  const s2 = frame - b2.start, s3 = frame - b3.start, s4 = frame - b4.start, s5 = frame - b5.start;

  const enter = progress(frame, 0, 10); // crossfade in

  // Beats 1–2: calculation.
  const calcOut = progress(s3, 0, 12, easings.inCubic);
  const tagIn = progress(frame, 4, 16, easings.outCubic);
  const calcIn = progress(frame, 10, 26, easings.outCubic);
  const coordIn = progress(frame, 28, 44, easings.outCubic);
  const hardwareIn = progress(frame, 46, 62, easings.outCubic);
  const arrowsIn = [progress(frame, 50, 76, easings.outCubic), progress(frame, 70, 96, easings.outCubic)];
  const calcActive = envelope(frame, 96, 104, 124, 140);
  const outArrows = progress(s2, 0, 18, easings.outCubic);
  const markerIn = progress(s2, 12, 26, easings.outBack);
  const stepsTaken = POSITION_TRACK.targetStep * progress(s2, 30, 78);
  const ticksLit = TICKS.count * progress(s2, 36, 86);
  const motorAngle = MOTOR.stepDegrees * Math.floor(ticksLit);
  const outputsIn = progress(s2, 10, 24, easings.outCubic);

  // Beat 3: different machines.
  const machinesOut = progress(s4, 0, 12, easings.inCubic);
  const machineDraw = progress(s3, 4, 24, easings.outCubic);
  const machinePath = progress(s3, 18, 62, easings.inOutSine);

  // Beats 4–5: the chain.
  const stagesIn = [stagger(s4, 40, 0, 0, 14), stagger(s4, 58, 0, 0, 14), stagger(s4, 80, 0, 0, 14), progress(s5, 0, 10, easings.outCubic)];
  const connectors = [progress(s4, 50, 60, easings.outCubic), progress(s4, 72, 82, easings.outCubic), progress(s5, 0, 8, easings.outCubic)];
  const slotHint = progress(s4, 20, 34) * (1 - stagesIn[3]!);
  const pulse = s5 >= 0 ? 3 * progress(s5, 8, 30, easings.inOutSine) : -1;
  const finale = progress(s5, 28, 38, easings.outCubic);
  const stageGlow = (i: number) => Math.max(pulse >= 0 ? clamp(1 - Math.abs(pulse - i) * 1.4) : 0, finale * 0.6);
  const labels = [beatText(b4, 0), beatText(b4, 1), beatText(b4, 2), after(beatText(b5, 1))];
  const motorSpin = s5 >= 0 ? (s5 * 6 + 220 * progress(s5, 24, 40, easings.outCubic)) : 0;

  return (
    <AbsoluteFill style={{ opacity: enter }}>
      <Canvas>
        <defs><GlowFilters prefix={ID} /></defs>

        {/* Beats 1–2: inputs → Klipper calculation → outputs. */}
        {calcOut < 1 ? (
          <g opacity={1 - calcOut} transform={`translate(0 ${-50 * calcOut})`}>
            <InputCard {...INPUTS.coordinates} appear={coordIn} label={beatText(b1, 2)}>
              <MiniAxes center={{ x: INPUTS.coordinates.center.x, y: INPUTS.coordinates.center.y - 26 }} />
            </InputCard>
            <InputCard {...INPUTS.hardware} appear={hardwareIn} label={beatText(b1, 1)}>
              <FilamentPrinter x={INPUTS.hardware.center.x - 110} y={INPUTS.hardware.center.y - 104} width={210} height={150}
                draw={hardwareIn} frame={frame} idPrefix={`${ID}-hw`} />
            </InputCard>
            <Arrow from={{ x: INPUTS.coordinates.center.x, y: INPUTS.coordinates.center.y + 134 }}
              control={{ x: INPUTS.coordinates.center.x, y: CALC.center.y - 40 }}
              to={{ x: CALC.center.x - 150, y: CALC.center.y - CALC.height / 2 - 14 }} progress={arrowsIn[0]!}
              glowFilter={`${ID}-soft`} />
            <Arrow from={{ x: INPUTS.hardware.center.x, y: INPUTS.hardware.center.y + 134 }}
              control={{ x: INPUTS.hardware.center.x, y: CALC.center.y - 40 }}
              to={{ x: CALC.center.x + 150, y: CALC.center.y - CALC.height / 2 - 14 }} progress={arrowsIn[1]!}
              glowFilter={`${ID}-soft`} />
            <DiagramNode center={CALC.center} width={CALC.width} height={CALC.height} appear={calcIn} active={calcActive}
              label="Klipper" labelSize={60} glowFilter={`${ID}-glow`}>
              <Gear center={{ x: CALC.center.x + CALC.width / 2 - 70, y: CALC.center.y }} angle={frame * 2 + calcActive * 90}
                appear={calcIn} />
            </DiagramNode>
            {s2 >= 0 ? (
              <g>
                <Arrow from={{ x: CALC.center.x - 60, y: CALC.center.y + CALC.height / 2 + 12 }}
                  control={{ x: 290, y: CALC.center.y + 120 }} to={{ x: 290, y: POSITION_TRACK.y - 64 }} progress={outArrows}
                  glowFilter={`${ID}-soft`} />
                <Arrow from={{ x: CALC.center.x + 60, y: CALC.center.y + CALC.height / 2 + 12 }}
                  control={{ x: 760, y: CALC.center.y + 120 }} to={{ x: 760, y: TICKS.y - 64 }} progress={outArrows}
                  glowFilter={`${ID}-soft`} />
                <PositionTrack appear={outputsIn} marker={markerIn} steps={stepsTaken} />
                <TimingTicks x={TICKS.x} y={TICKS.y} width={TICKS.width} count={TICKS.count} lit={ticksLit} appear={outputsIn} />
                <Motor center={MOTOR.center} size={MOTOR.size} angle={motorAngle} appear={outputsIn}
                  litTick={ticksLit >= 1 ? Math.floor(ticksLit) : null} active={ticksLit > 0 && ticksLit < TICKS.count ? 0.6 : 0}
                  glowFilter={`${ID}-soft`} />
                <SvgLabel x={290} y={OUTPUT_LABEL_Y} text={beatText(b2, 0)} appear={progress(s2, 18, 30)} />
                <SvgLabel x={760} y={OUTPUT_LABEL_Y} text={beatText(b2, 1)} appear={progress(s2, 40, 52)} />
              </g>
            ) : null}
          </g>
        ) : null}

        {/* Beat 3: two generic machines, two distinct movement paths. */}
        {s3 >= 0 && machinesOut < 1 ? (
          <g opacity={1 - machinesOut}>
            {MACHINES.map((machine, i) => (
              <MechanicalIllustration key={i} {...machine.box} outline={machine.outline} path={machine.path}
                draw={machineDraw} progress={machinePath} frame={frame} pathColor={i === 0 ? colors.cyan : colors.purple}
                glowFilter={`${ID}-soft`} softFilter={`${ID}-soft`} />
            ))}
          </g>
        ) : null}

        {/* Beats 4–5: Model → Layers → Commands → Motor motion. */}
        {s4 >= 0 ? (
          <g>
            {CHAIN.centers.slice(0, 3).map((y, i) => (
              <Arrow key={i} from={{ x: 540, y: y + CHAIN.height / 2 + 6 }} to={{ x: 540, y: CHAIN.centers[i + 1]! - CHAIN.height / 2 - 10 }}
                progress={connectors[i]!} width={7} glowFilter={`${ID}-soft`}
                pulse={pulse >= i && pulse <= i + 1 ? pulse - i : null} />
            ))}
            {slotHint > 0 ? (
              <rect x={CHAIN.x} y={CHAIN.centers[3]! - CHAIN.height / 2} width={CHAIN.width} height={CHAIN.height} rx={28}
                fill="none" stroke={colors.line} strokeWidth={3} strokeDasharray="10 12" opacity={slotHint} />
            ) : null}
            {CHAIN.centers.map((y, i) => (
              <ChainStage key={i} index={i} y={y} appear={stagesIn[i]!} glow={stageGlow(i)} label={labels[i]!} frame={frame}
                motorAngle={motorSpin} />
            ))}
          </g>
        ) : null}
      </Canvas>

      <TechLabel text={beatText(b1, 0)} x={72} y={262} anchor="left" tone="source" size={40} appear={tagIn * (1 - calcOut)} />
      {s3 >= 0 && machinesOut < 1 ? (
        <AnimatedText text={beatText(b3, 0)} frame={s3} fps={fps} top={280} size={84} emphasis={0} underline={[10, 22]}
          opacity={1 - machinesOut} />
      ) : null}
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ parts */

const InputCard: React.FC<{
  center: { x: number; y: number }; width: number; height: number; appear: number; label: string; children: React.ReactNode;
}> = ({ center, width, height, appear, label, children }) => (
  <g opacity={appear} transform={`translate(0 ${(1 - appear) * 30})`}>
    <rect x={center.x - width / 2} y={center.y - height / 2} width={width} height={height} rx={26} fill={colors.surface}
      fillOpacity={0.7} stroke={colors.line} strokeWidth={2} />
    {children}
    <text x={center.x} y={center.y + height / 2 - 26} textAnchor="middle" fill={colors.text} fontFamily={fontFamily}
      fontWeight={700} fontSize={42}>{label}</text>
  </g>
);

/** Mini X/Y/Z axes in the Scene 04 colours. */
const MiniAxes: React.FC<{ center: { x: number; y: number } }> = ({ center }) => (
  <g transform={`translate(${center.x} ${center.y})`} strokeWidth={7} strokeLinecap="round">
    <line x1={0} y1={0} x2={92} y2={40} stroke={colors.cyan} />
    <line x1={0} y1={0} x2={-92} y2={40} stroke={colors.purple} />
    <line x1={0} y1={0} x2={0} y2={-86} stroke={colors.amber} />
    <circle r={9} fill={colors.text} />
    <circle cx={22} cy={-30} r={10} fill={colors.text} />
    <line x1={22} y1={-30} x2={22} y2={10} stroke={colors.text} strokeWidth={3} strokeDasharray="3 6" />
  </g>
);

const Gear: React.FC<{ center: { x: number; y: number }; angle: number; appear: number }> = ({ center, angle, appear }) => (
  <g transform={`translate(${center.x} ${center.y}) rotate(${angle})`} opacity={appear}>
    {Array.from({ length: 8 }, (_, i) => (
      <rect key={i} x={-7} y={-40} width={14} height={18} rx={3} fill={colors.purple} transform={`rotate(${i * 45})`} />
    ))}
    <circle r={27} fill={colors.surface} stroke={colors.purple} strokeWidth={6} />
    <circle r={9} fill={colors.purple} />
  </g>
);

/** Quantized position output: the marker advances in discrete steps along a ticked track. */
const PositionTrack: React.FC<{ appear: number; marker: number; steps: number }> = ({ appear, marker, steps }) => {
  const { left, right, y } = POSITION_TRACK;
  const x = stepPosition(steps);
  return (
    <g opacity={appear}>
      <line x1={left} y1={y} x2={right} y2={y} stroke={colors.line} strokeWidth={8} strokeLinecap="round" />
      {Array.from({ length: POSITION_TRACK.steps + 1 }, (_, i) => {
        const tx = left + ((right - left) * i) / POSITION_TRACK.steps;
        return <line key={i} x1={tx} y1={y - 20} x2={tx} y2={y + 20} stroke={tx <= x ? colors.amber : colors.muted}
          strokeWidth={4} strokeLinecap="round" opacity={tx <= x ? 0.9 : 0.5} />;
      })}
      <line x1={left} y1={y} x2={x} y2={y} stroke={colors.amber} strokeWidth={8} strokeLinecap="round" />
      <g transform={`translate(${x} ${y}) scale(${marker})`}>
        <path d="M -22 -58 L 22 -58 L 0 -26 Z" fill={colors.amber} />
        <circle r={14} fill={colors.amber} />
        <circle r={5} fill="#FFF7E6" />
      </g>
    </g>
  );
};

const SvgLabel: React.FC<{ x: number; y: number; text: string; appear: number }> = ({ x, y, text, appear }) => (
  <text x={x} y={y} textAnchor="middle" fill={colors.text} fontFamily={fontFamily} fontWeight={700} fontSize={46}
    opacity={appear}>{text}</text>
);

const chainLathe = modelProfile(0.3);
const chainLayers = layersFromProfile(modelProfile(0.3), LAYER_COUNT);

/** One chain stage: card, reused scene artwork as its icon, label. */
const ChainStage: React.FC<{
  index: number; y: number; appear: number; glow: number; label: string; frame: number; motorAngle: number;
}> = ({ index, y, appear, glow, label, frame, motorAngle }) => {
  if (appear <= 0) return null;
  const iconX = CHAIN.x + 130;
  const accent = index === 3 ? colors.amber : colors.cyan;
  return (
    <g opacity={appear} transform={`translate(${(1 - appear) * -40} 0)`}>
      {glow > 0 ? <rect x={CHAIN.x} y={y - CHAIN.height / 2} width={CHAIN.width} height={CHAIN.height} rx={28} fill={accent}
        opacity={0.3 * glow} filter={`url(#${ID}-glow)`} /> : null}
      <rect x={CHAIN.x} y={y - CHAIN.height / 2} width={CHAIN.width} height={CHAIN.height} rx={28} fill={colors.surface}
        stroke={glow > 0.05 ? accent : colors.line} strokeWidth={3 + 2 * glow} />
      {index === 0 ? (
        <IsoLathe base={{ x: iconX, y: y + 56 }} height={MODEL.height * 0.3} profile={chainLathe} rotation={frame * 0.012}
          rings={4} meridians={6} clipId={`${ID}-chain-model`} />
      ) : index === 1 ? (
        <LayerStack cx={iconX} baseY={y + 60} layers={chainLayers} layerHeight={(MODEL.height * 0.3) / LAYER_COUNT - 3} gap={3}
          built={LAYER_COUNT} stateOf={() => "done"} />
      ) : index === 2 ? (
        <InstructionMarks x={iconX - 80} width={170} seed={2}
          rows={[-38, 0, 38].map((dy) => ({ y: y + dy, appear: 1, state: "done" as const }))} />
      ) : (
        <Motor center={{ x: iconX, y }} size={128} angle={motorAngle} litTick={Math.floor(motorAngle / 30)}
          active={glow} glowFilter={`${ID}-soft`} />
      )}
      <text x={CHAIN.x + 290} y={y + 22} fill={colors.text} fontFamily={fontFamily} fontWeight={700} fontSize={64}>{label}</text>
    </g>
  );
};
