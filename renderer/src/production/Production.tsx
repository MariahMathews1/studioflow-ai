/**
 * Generic production composition (Phase 5.5B): any prepared project renders through
 * the existing generic VisualCompositionView, real narration audio and the existing
 * word-timed Captions. No topic-specific scenes, geometry or logic live here.
 */
import React from "react";
import { Audio } from "@remotion/media";
import { AbsoluteFill, staticFile } from "remotion";
import { Captions } from "../components/Captions";
import { VisualCompositionView } from "../composition/VisualCompositionView";
import { colors, fontFamily } from "../design/tokens";
import { parseProductionManifest, ProductionManifestError, type ProductionManifest } from "./manifest";

export type ProductionProps = {
  /** staticFile() path of prepared/productions/<project>/<production>/production-manifest.json. */
  manifestPath: string | null;
  /** Filled by calculateMetadata after full validation; never passed by hand. */
  manifest: ProductionManifest | null;
  /** Development only: safe-area guides and caption timing provenance. Off for review exports. */
  showGuides: boolean;
};

export async function loadProductionManifest(manifestPath: string): Promise<ProductionManifest> {
  const response = await fetch(staticFile(manifestPath));
  if (!response.ok) {
    throw new ProductionManifestError(
      `Production manifest ${manifestPath} is missing. Run \`python -m scripts.prepare_production ...\` (docs/PRODUCTION_RENDERING.md).`);
  }
  return parseProductionManifest(await response.json(), manifestPath).manifest;
}

export const Production: React.FC<ProductionProps> = ({ manifest, showGuides }) => {
  if (!manifest) {
    return (
      <AbsoluteFill style={{ background: colors.background, color: colors.text, fontFamily, fontSize: 44, padding: 80,
        justifyContent: "center" }}>
        No production selected. Pass --props with a prepared manifestPath (docs/PRODUCTION_RENDERING.md).
      </AbsoluteFill>
    );
  }
  return (
    <AbsoluteFill style={{ background: colors.background, fontFamily }}>
      <Audio src={staticFile(manifest.audio.file)} />
      <VisualCompositionView composition={manifest.visual.composition} outline={manifest.visual.outline}
        showGuides={showGuides} showTimeline={false} />
      <Captions captions={manifest.captions} showTimingProvenance={showGuides} />
    </AbsoluteFill>
  );
};
