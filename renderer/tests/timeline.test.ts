import { describe, expect, it } from "vitest";
import { ManifestError, parseManifest } from "../src/data/schema";
import { activeWordIndex, beatIndexAtFrame, captionAtFrame, sceneIndexAtFrame, wordsByLine } from "../src/data/timeline";
import { fixtureManifest } from "./fixture";

const mutate = (change: (m: ReturnType<typeof fixtureManifest>) => void) => {
  const manifest = fixtureManifest();
  change(manifest);
  return manifest;
};

describe("manifest validation", () => {
  it("accepts a consistent manifest", () => {
    expect(parseManifest(fixtureManifest()).video.duration_in_frames).toBe(120);
  });

  it.each([
    ["scene gap", (m: ReturnType<typeof fixtureManifest>) => { m.scenes[1]!.start_frame = 99; m.scenes[1]!.beats[0]!.start_frame = 99; }],
    ["timeline shorter than audio", (m: ReturnType<typeof fixtureManifest>) => { m.video.narration_duration_seconds = 5; }],
    ["caption overlap", (m: ReturnType<typeof fixtureManifest>) => { m.captions.items[1]!.start_frame = 50; }],
    ["caption beyond end", (m: ReturnType<typeof fixtureManifest>) => { m.captions.items[1]!.end_frame = 121; }],
    ["altered caption text", (m: ReturnType<typeof fixtureManifest>) => { m.captions.items[0]!.lines = ["How does a", "printer know"]; }],
    ["beats not tiling", (m: ReturnType<typeof fixtureManifest>) => { m.scenes[1]!.beats[1]!.start_frame = 111; }],
    ["style drift", (m: ReturnType<typeof fixtureManifest>) => { m.style.primary = "#00FF00"; }],
    ["caption area moved", (m: ReturnType<typeof fixtureManifest>) => { m.captions.style.area.y = 1500; }],
    ["wrong resolution", (m: ReturnType<typeof fixtureManifest>) => { (m.video as { width: number }).width = 720; }],
    ["three caption lines", (m: ReturnType<typeof fixtureManifest>) => { m.captions.items[0]!.lines = ["How does", "a 3D", "printer know"]; }],
  ])("rejects %s", (_name, change) => {
    expect(() => parseManifest(mutate(change))).toThrow(ManifestError);
  });
});

describe("frame selection", () => {
  const manifest = parseManifest(fixtureManifest());

  it("selects scenes by half-open frame ranges", () => {
    expect(sceneIndexAtFrame(manifest.scenes, 0)).toBe(0);
    expect(sceneIndexAtFrame(manifest.scenes, 97)).toBe(0);
    expect(sceneIndexAtFrame(manifest.scenes, 98)).toBe(1);
    expect(sceneIndexAtFrame(manifest.scenes, 119)).toBe(1);
    expect(sceneIndexAtFrame(manifest.scenes, 120)).toBe(-1);
    expect(beatIndexAtFrame(manifest.scenes[1]!, 110)).toBe(1);
  });

  it("selects captions and the active word without gaps in highlighting", () => {
    expect(captionAtFrame(manifest.captions.items, 55)?.caption_id).toBe("cap-001");
    expect(captionAtFrame(manifest.captions.items, 56)?.caption_id).toBe("cap-002");
    expect(captionAtFrame(manifest.captions.items, 80)).toBeNull();
    const first = manifest.captions.items[0]!;
    expect(activeWordIndex(first, 0, 30)).toBe(0);
    expect(activeWordIndex(first, 20, 30)).toBe(3); // 0.667 s falls inside "3D".
    expect(activeWordIndex(first, 55, 30)).toBe(5);
  });

  it("maps words onto lines verbatim, including merged punctuation tokens", () => {
    expect(wordsByLine(manifest.captions.items[0]!)).toEqual([[0, 1, 2, 3], [4, 5]]);
    expect(wordsByLine(manifest.captions.items[1]!)).toEqual([[0, 1, 2]]);
  });
});
