/**
 * Generic visual composition renderer: draws any validated composition with the
 * shared backdrop, the channel design system and the component adapters. Independent
 * of the hand-built pilot scenes.
 */
import React, { useMemo } from "react";
import { AbsoluteFill, Sequence, useCurrentFrame, useVideoConfig } from "remotion";
import { SafeAreaGuides } from "../components/SafeAreaGuides";
import { colors, fontFamily } from "../design/tokens";
import { Backdrop, Canvas, GlowFilters, TechLabel } from "../graphics";
import { renderElement } from "./adapters";
import { CATALOG } from "./catalog";
import { paintOrder, prepareComposition } from "./prepare";
import type { VisualComposition } from "./schema.generated";
import { beatAt, elementState, sceneAt, type SceneWindow, type Timeline } from "./timeline";

export type VisualCompositionProps = {
  /** Composition JSON (validated before rendering). */
  composition: unknown;
  /** Storyboard outline JSON: the only source of timing. */
  outline: unknown;
  showGuides: boolean;
  /** Scene/beat/progress readout in the platform-UI strip, for frame-by-frame review. */
  showTimeline: boolean;
};

const SceneView: React.FC<{ scene: VisualComposition["scenes"][number]; window: SceneWindow }> = ({ scene, window }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill>
      {paintOrder(scene.elements).map((element) => {
        const state = elementState(element, window, frame);
        if (!state.visible) return null;
        const id = `vc-${scene.scene_id}-${element.element_id}`;
        const out = renderElement({ element, state, frame, fps, id });
        const { box } = element;
        return (
          <AbsoluteFill key={element.element_id}>
            {out.svg ? <Canvas><defs><GlowFilters prefix={id} /></defs>{out.svg}</Canvas> : null}
            {out.html}
            {element.illustrative_label !== null ? (
              <TechLabel text={element.illustrative_label} x={box.x + box.width} y={box.y + 46} anchor="right"
                tone="illustrative" appear={Math.min(1, Math.max(0, state.age / 10)) * state.fade} />
            ) : null}
          </AbsoluteFill>
        );
      })}
    </AbsoluteFill>
  );
};

const TimelineReadout: React.FC<{ timeline: Timeline; frame: number }> = ({ timeline, frame }) => {
  const scene = sceneAt(timeline, frame);
  const beat = beatAt(scene, frame - scene.start);
  const local = frame - scene.start - beat.start;
  return (
    <div style={{ position: "absolute", left: 72, right: 72, top: 1640, fontSize: 30, fontWeight: 600, color: colors.muted,
      letterSpacing: 1, lineHeight: 1.5 }}>
      <div>{beat.beatId} · {beat.component}{beat.illustrative ? " · illustrative" : ""}</div>
      <div>beat frame {local}/{beat.duration} ({Math.round((100 * local) / beat.duration)}%) · video frame {frame}/{timeline.totalFrames}</div>
      <div style={{ marginTop: 10, height: 8, borderRadius: 4, background: colors.surface }}>
        <div style={{ width: `${(100 * local) / beat.duration}%`, height: 8, borderRadius: 4, background: colors.cyan }} />
      </div>
    </div>
  );
};

export const VisualCompositionView: React.FC<VisualCompositionProps> = ({ composition, outline, showGuides, showTimeline }) => {
  const frame = useCurrentFrame();
  // Throws CompositionRenderError for invalid input: never a silent placeholder.
  const prepared = useMemo(() => prepareComposition(composition, outline), [composition, outline]);
  const { timeline } = prepared;
  const { canvas } = CATALOG;
  return (
    <AbsoluteFill style={{ background: colors.background, fontFamily }}>
      <Backdrop frame={frame} idPrefix="vc-bg" />
      {timeline.scenes.map((window, i) => (
        <Sequence key={window.sceneId} name={window.sceneId} from={window.start} durationInFrames={window.end - window.start}>
          <SceneView scene={prepared.composition.scenes[i]!} window={window} />
        </Sequence>
      ))}
      {showGuides ? <SafeAreaGuides areas={{ content: canvas.content_safe_area, captions: canvas.caption_reserved_area,
        platform_ui_bottom_px: canvas.platform_ui_reserved_bottom_px }} /> : null}
      {prepared.composition.is_synthetic_test_data ? (
        <div style={{ position: "absolute", top: 64, left: 0, right: 0, display: "flex", justifyContent: "center" }}>
          <div style={{ fontSize: 28, fontWeight: 700, letterSpacing: 1, color: colors.background, background: colors.amber,
            padding: "8px 18px", borderRadius: 10 }}>
            SYNTHETIC DEVELOPMENT DEMO · UNSUITABLE FOR PUBLICATION
          </div>
        </div>
      ) : null}
      {showTimeline ? <TimelineReadout timeline={timeline} frame={frame} /> : null}
    </AbsoluteFill>
  );
};
