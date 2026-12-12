import React from "react";
import { Composition, Folder } from "remotion";
import { DEMOS, demoCompositionId } from "./composition/demos";
import { prepareComposition } from "./composition/prepare";
import { VisualCompositionView, type VisualCompositionProps } from "./composition/VisualCompositionView";
import { loadManifest } from "./data/loadManifest";
import { video } from "./design/tokens";
import { fontsReady } from "./design/fonts";
import { Pilot, type PilotProps } from "./Pilot";
import { loadProductionManifest, Production, type ProductionProps } from "./production/Production";

void fontsReady; // Start loading vendored fonts before any frame renders.

export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="Pilot"
      component={Pilot}
      width={video.width}
      height={video.height}
      fps={video.fps}
      durationInFrames={2194}
      defaultProps={{ manifest: null, showGuides: false } satisfies PilotProps}
      calculateMetadata={async ({ props }) => {
        // The prepared manifest is authoritative for duration; validated at runtime.
        const manifest = await loadManifest();
        return {
          durationInFrames: manifest.video.duration_in_frames,
          fps: manifest.video.fps,
          width: manifest.video.width,
          height: manifest.video.height,
          props: { ...props, manifest },
        };
      }}
    />
    {/* Phase 5.3: saved agent output via --props=<renderer-input.json>. */}
    <Composition
      id="Visual-composition"
      component={VisualCompositionView}
      width={video.width}
      height={video.height}
      fps={video.fps}
      durationInFrames={1}
      defaultProps={{ composition: DEMOS[6]!.composition, outline: DEMOS[6]!.outline,
        showGuides: false, showTimeline: true } satisfies VisualCompositionProps}
      calculateMetadata={({ props }) => {
        const { timeline } = prepareComposition(props.composition, props.outline);
        return { durationInFrames: timeline.totalFrames };
      }}
    />
    {/* Phase 5.5B: generic production render of any prepared project via
        --props='{"manifestPath":"prepared/productions/<project>/<production>/production-manifest.json"}'. */}
    <Composition
      id="Production"
      component={Production}
      width={video.width}
      height={video.height}
      fps={video.fps}
      durationInFrames={1}
      defaultProps={{ manifestPath: null, manifest: null, showGuides: false } satisfies ProductionProps}
      calculateMetadata={async ({ props }) => {
        if (!props.manifestPath) return { props: { ...props, manifest: null } };
        // Fully validated (identities, isolation, frame-exact timing) before any frame renders.
        const manifest = await loadProductionManifest(props.manifestPath);
        return { durationInFrames: manifest.video.duration_in_frames, fps: manifest.video.fps,
          width: manifest.video.width, height: manifest.video.height, props: { ...props, manifest } };
      }}
    />
    {/* Phase 5.2: generic renderer previews of the synthetic examples (development only). */}
    <Folder name="Synthetic-demos">
      {DEMOS.map((demo) => (
        <Composition
          key={demo.id}
          id={demoCompositionId(demo.id)}
          component={VisualCompositionView}
          width={video.width}
          height={video.height}
          fps={video.fps}
          durationInFrames={1}
          defaultProps={{ composition: demo.composition, outline: demo.outline, showGuides: false,
            showTimeline: true } satisfies VisualCompositionProps}
          calculateMetadata={({ props }) => {
            // Validates (throws clearly on invalid input); duration comes from the storyboard outline.
            const { timeline } = prepareComposition(props.composition, props.outline);
            return { durationInFrames: timeline.totalFrames };
          }}
        />
      ))}
    </Folder>
  </>
);
