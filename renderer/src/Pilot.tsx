import React from "react";
import { Audio } from "@remotion/media";
import { AbsoluteFill, Sequence, staticFile, useCurrentFrame } from "remotion";
import { Captions } from "./components/Captions";
import { SafeAreaGuides } from "./components/SafeAreaGuides";
import type { RenderManifest } from "./data/schema";
import { colors, fontFamily } from "./design/tokens";
import { Backdrop } from "./graphics";
import { PlaceholderScene } from "./scenes/PlaceholderScene";
import { PILOT_COMPOSITIONS } from "./scenes/pilot/compositions";
import { resolveComposition } from "./storyboard/resolve";

export type PilotProps = {
  manifest: RenderManifest | null;
  showGuides: boolean;
};

/**
 * Scenes render through a bound composition when one matches (same script, same beat
 * components, long enough beats); every other scene renders a labeled placeholder.
 */
export const Pilot: React.FC<PilotProps> = ({ manifest, showGuides }) => {
  const frame = useCurrentFrame();
  if (!manifest) {
    return (
      <AbsoluteFill style={{ background: colors.background, color: colors.text, fontFamily,
        fontSize: 44, padding: 80, justifyContent: "center" }}>
        Render manifest not loaded. Run the asset preparation command (docs/RENDERER.md).
      </AbsoluteFill>
    );
  }
  return (
    <AbsoluteFill style={{ background: colors.background, fontFamily }}>
      <Audio src={staticFile(manifest.audio.file)} />
      <Backdrop frame={frame} />
      {manifest.scenes.map((scene) => {
        const { composition, reasons } = resolveComposition(PILOT_COMPOSITIONS, scene, manifest.identity.script_id);
        return (
          <Sequence key={scene.scene_id} name={scene.scene_id} from={scene.start_frame}
            durationInFrames={scene.end_frame - scene.start_frame}>
            {composition ? <composition.Component scene={scene} /> : <PlaceholderScene scene={scene} reasons={reasons} />}
          </Sequence>
        );
      })}
      <Captions captions={manifest.captions} showTimingProvenance={showGuides} />
      {showGuides ? <SafeAreaGuides areas={manifest.safe_areas} /> : null}
      {manifest.provenance.storyboard_is_simulated ? (
        <div style={{ position: "absolute", top: 40, right: 40, fontSize: 28, fontWeight: 700,
          color: colors.background, background: colors.amber, padding: "6px 14px", borderRadius: 10 }}>
          SIMULATED — UNSUITABLE FOR PUBLICATION
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
