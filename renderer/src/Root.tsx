import React from "react";
import { Composition } from "remotion";
import { loadManifest } from "./data/loadManifest";
import { video } from "./design/tokens";
import { fontsReady } from "./design/fonts";
import { Pilot, type PilotProps } from "./Pilot";

void fontsReady; // Start loading vendored fonts before any frame renders.

export const RemotionRoot: React.FC = () => (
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
);
