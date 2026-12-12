import { staticFile } from "remotion";
import { ManifestError, parseManifest, type RenderManifest } from "./schema";

export const MANIFEST_PATH = "prepared/current/render-manifest.json";

export async function loadManifest(): Promise<RenderManifest> {
  const response = await fetch(staticFile(MANIFEST_PATH));
  if (!response.ok) {
    throw new ManifestError(
      "Prepared render assets are missing. From the repository root run `python -m scripts.prepare_render ...` (see docs/RENDERER.md).",
    );
  }
  return parseManifest(await response.json());
}
