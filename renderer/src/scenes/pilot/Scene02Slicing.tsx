import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import type { Scene } from "../../data/schema";
import { colors } from "../../design/tokens";
import {
  AnimatedText, Arrow, Canvas, DiagramNode, FilamentPrinter, GlowFilters, IllustrationPanel, InstructionMarks,
  IsoLathe, LayerStack, TechLabel, layersFromProfile, type LayerState,
} from "../../graphics";
import { easings, progress, stagger, wave } from "../../motion/easing";
import { beatText, localBeats } from "../../storyboard/beats";
import {
  INTRO_LABELS, LAYER_COUNT, MARKS, MODEL, MODEL_BASE_LOCAL, PANEL, POSES, PRINTER, SLICER, STACK_POSES, layerHeight, layerMidY,
  mixPose, modelProfile, type Pose,
} from "./scene02Config";

const ID = "s02";

/**
 * Scene 02: a digital model becomes layer-organized instructions.
 * Beat 1 printer + wireframe model; beat 2 model → slicer → emerging stack; beat 3
 * the stack separates into layers with abstract instruction marks. The same model
 * profile drives the wireframe and every layer, so it stays recognizable.
 */
export const Scene02Slicing: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const beats = localBeats(scene); // The binding guarantees exactly three beats.
  const b1 = beats[0]!, b2 = beats[1]!, b3 = beats[2]!;
  const duration = scene.end_frame - scene.start_frame;
  const s2 = frame - b2.start;
  const s3 = frame - b3.start;

  const enter = progress(frame, 0, 10);
  const exit = 1 - progress(frame, duration - 8, duration);

  // Beat 1: printer draws on, then the model scales into its viewport.
  const printerDraw = progress(frame, 2, 32, easings.outCubic);
  const printerOut = progress(s2, 0, 18, easings.inCubic);
  const panelIn = progress(frame, 62, 80, easings.outCubic);
  const modelIn = progress(frame, 70, 100, easings.outBack);
  const modelDraw = progress(frame, 70, 104, easings.outCubic);

  // Beat 2: the model moves into the flow; slicer, arrows, slicing plane, emerging stack.
  const toFlow = progress(s2, 0, 26, easings.inOutCubic);
  const pose: Pose = mixPose(POSES.intro, POSES.flow, toFlow);
  const slicerIn = progress(s2, 10, 26, easings.outCubic);
  const arrowIn = progress(s2, 26, 42, easings.outCubic);
  const pulse = s2 >= 40 && s2 <= 58 ? progress(s2, 40, 58, easings.inOutSine) : null;
  const slicing = progress(s2, 46, 80, easings.inOutSine);
  const arrowOut = progress(s2, 54, 68, easings.outCubic);
  const built = LAYER_COUNT * progress(s2, 60, 86);

  // Beat 3: flow stages leave; the stack separates and layers light up with instruction marks.
  const flowOut = progress(s3, 0, 18, easings.inCubic);
  const explode = progress(s3, 4, 28, easings.inOutCubic);
  const stackPose = mixPose(STACK_POSES.emerge, STACK_POSES.exploded, explode);
  const highlight = progress(s3, 24, 74);
  const activeLayer = Math.min(LAYER_COUNT, Math.floor(highlight * LAYER_COUNT));
  const layerState = (i: number): LayerState =>
    s3 < 24 ? "pending" : i < activeLayer ? "done" : i === activeLayer ? "active" : "pending";

  const rotation = frame * 0.012;
  const sliceLines = slicing > 0
    ? Array.from({ length: LAYER_COUNT - 1 }, (_, i) => (i + 1) / LAYER_COUNT).filter((t) => t <= slicing)
    : [];
  const flowOpacity = 1 - flowOut;
  const stackLayers = layersFromProfile(modelProfile(stackPose.scale), LAYER_COUNT);

  return (
    <AbsoluteFill style={{ opacity: enter * exit }}>
      <Canvas>
        <defs><GlowFilters prefix={ID} /></defs>

        {/* Printer (beat 1), sliding away as the flow begins. */}
        {printerOut < 1 ? (
          <g opacity={1 - printerOut} transform={`translate(${-80 * printerOut} 0)`}>
            <FilamentPrinter {...PRINTER} draw={printerDraw} frame={frame} head={0.5 + 0.2 * wave(frame, 90)} idPrefix={ID} />
          </g>
        ) : null}

        {/* Model viewport: one group, posed by translate + scale. */}
        <g opacity={flowOpacity} transform={`translate(${pose.x} ${pose.y - 40 * flowOut}) scale(${pose.scale})`}>
          <IllustrationPanel x={-PANEL.width / 2} y={-PANEL.height / 2} width={PANEL.width} height={PANEL.height}
            appear={panelIn} gizmo />
          <g transform={`translate(0 ${MODEL_BASE_LOCAL.y}) scale(${0.6 + 0.4 * modelIn}) translate(0 ${-MODEL_BASE_LOCAL.y})`}
            opacity={Math.min(1, modelIn * 1.4)}>
            <IsoLathe base={MODEL_BASE_LOCAL} height={MODEL.height} profile={modelProfile(1)} draw={modelDraw}
              rotation={rotation} clipId={`${ID}-model-clip`} sliceLines={sliceLines}
              plane={slicing > 0 && slicing < 1 ? slicing : null} />
          </g>
        </g>

        {/* Flow: model → slicer → stack. */}
        <g opacity={flowOpacity} transform={`translate(0 ${-40 * flowOut})`}>
          <Arrow from={{ x: POSES.flow.x + 132, y: POSES.flow.y }} to={{ x: SLICER.center.x - SLICER.width / 2 - 16, y: SLICER.center.y }}
            progress={arrowIn} glowFilter={`${ID}-soft`} pulse={pulse} />
          <DiagramNode center={SLICER.center} width={SLICER.width} height={SLICER.height} appear={slicerIn}
            active={slicing > 0 && slicing < 1 ? 1 : Math.max(0, 1 - progress(s2, 80, 88))} variant="window"
            label={beatText(b2, 1)} glowFilter={`${ID}-glow`}>
            <SlicerScan center={SLICER.center} width={SLICER.width} height={SLICER.height} progress={slicing} />
          </DiagramNode>
          <Arrow from={{ x: SLICER.center.x, y: SLICER.center.y + SLICER.height / 2 + 14 }}
            control={{ x: SLICER.center.x, y: 790 }} to={{ x: 648, y: 842 }} progress={arrowOut} glowFilter={`${ID}-soft`} />
        </g>

        {/* The stack: emerges compact in beat 2, separates in beat 3. */}
        <LayerStack cx={stackPose.cx} baseY={stackPose.baseY} layers={stackLayers} layerHeight={layerHeight(stackPose)}
          gap={stackPose.gap} built={built} stateOf={layerState} glowFilter={`${ID}-soft`} />

        {/* Leaders and instruction marks beside successive layers. */}
        {s3 >= 0 ? (
          <g>
            {stackLayers.map((layer, i) => {
              const appear = stagger(s3, 22, i, 3, 10);
              if (appear <= 0) return null;
              const y = layerMidY(stackPose, i);
              const from = stackPose.cx + (layer.bottomRadius + layer.topRadius) / 2 + 14;
              const state = layerState(i);
              return (
                <line key={i} x1={from} y1={y} x2={from + (MARKS.x - 22 - from) * appear} y2={y}
                  stroke={state === "active" ? colors.amber : state === "done" ? colors.cyan : colors.muted}
                  strokeWidth={3} strokeDasharray="2 9" strokeLinecap="round" opacity={0.8} />
              );
            })}
            <InstructionMarks x={MARKS.x} width={MARKS.width} seed={2} glowFilter={`${ID}-soft`}
              rows={stackLayers.map((_, i) => ({ y: layerMidY(stackPose, i), appear: stagger(s3, 22, i, 3, 10), state: layerState(i) }))} />
          </g>
        ) : null}
      </Canvas>

      {/* Labels (storyboard on-screen text). */}
      <TechLabel text={beatText(b1, 0)} x={INTRO_LABELS.printer.x} y={INTRO_LABELS.printer.y} appear={progress(frame, 22, 38, easings.outCubic) * (1 - printerOut)}
        maxWidth={420} />
      <TechLabel text={beatText(b1, 1)} x={INTRO_LABELS.model.x} y={INTRO_LABELS.model.y} tone="cyan"
        appear={progress(frame, 90, 104, easings.outCubic) * (1 - progress(s2, 0, 10))} />
      <TechLabel text={beatText(b2, 0)} x={POSES.flow.x} y={664} tone="cyan"
        appear={progress(s2, 20, 32, easings.outCubic) * flowOpacity} size={44} />
      {s3 >= 0 ? (
        <AnimatedText text={beatText(b3, 0)} frame={s3} fps={fps} top={244} size={84} emphasis={0} underline={[12, 26]} />
      ) : null}
    </AbsoluteFill>
  );
};

/** Slicer body detail: stacked layer glyph with a cyan scan line while slicing. */
const SlicerScan: React.FC<{ center: { x: number; y: number }; width: number; height: number; progress: number }> = ({
  center, width, height, progress: p,
}) => {
  const top = center.y - height / 2 + 40;
  const bottom = center.y + height / 2;
  const scanY = bottom - 12 - (bottom - top - 24) * p;
  const left = center.x - width / 2 + 14;
  return (
    <g>
      <clipPath id={`${ID}-slicer-clip`}>
        <rect x={left} y={top} width={width - 28} height={bottom - top - 12} rx={14} />
      </clipPath>
      {p > 0 && p < 1 ? (
        <g clipPath={`url(#${ID}-slicer-clip)`}>
          <rect x={left} y={scanY} width={width - 28} height={bottom - scanY} fill={colors.cyan} opacity={0.08} />
          <line x1={left} x2={left + width - 28} y1={scanY} y2={scanY} stroke={colors.cyan} strokeWidth={4} opacity={0.9} />
        </g>
      ) : null}
    </g>
  );
};
