import React from "react";
import { Audio } from "@remotion/media";
import { AbsoluteFill, Sequence, staticFile } from "remotion";
import { Captions } from "./components/Captions";
import { SafeAreaGuides } from "./components/SafeAreaGuides";
import type { RenderManifest, Scene } from "./data/schema";
import { colors, fontFamily } from "./design/tokens";
import { PlaceholderScene } from "./scenes/PlaceholderScene";
import { Scene01Opening } from "./scenes/Scene01Opening";

export type PilotProps = {
  manifest: RenderManifest | null;
  showGuides: boolean;
};

/** Completed scene components; every other storyboard scene renders a labeled placeholder. */
const COMPLETED: Record<string, React.FC<{ scene: Scene }>> = { "scene-01": Scene01Opening };

export const Pilot: React.FC<PilotProps> = ({ manifest, showGuides }) => {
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
      {manifest.scenes.map((scene) => {
        const Component = COMPLETED[scene.scene_id] ?? PlaceholderScene;
        return (
          <Sequence key={scene.scene_id} name={scene.scene_id} from={scene.start_frame}
            durationInFrames={scene.end_frame - scene.start_frame}>
            <Component scene={scene} />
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
