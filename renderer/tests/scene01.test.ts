import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { parseManifest } from "../src/data/schema";
import { BED, START, TARGET_A, TARGET_B, TIMING, tipAt, trailPoints } from "../src/scenes/pilot/scene01Motion";

describe("scene 01 nozzle motion", () => {
  it("starts, visits both targets and settles", () => {
    expect(tipAt(0)).toEqual(START);
    expect(tipAt(TIMING.moveToA[1])).toEqual(TARGET_A);
    expect(tipAt(TIMING.moveToB[1])).toEqual(TARGET_B);
    expect(tipAt(97)).toEqual(TARGET_B);
  });

  it("stays above the bed and inside the content safe area on every frame", () => {
    for (let f = 0; f < 98; f += 0.25) {
      const p = tipAt(f);
      expect(p.y).toBeLessThan(BED.top - 40);
      expect(p.x).toBeGreaterThanOrEqual(BED.left);
      expect(p.x).toBeLessThanOrEqual(BED.right);
      expect(p.y - 190).toBeGreaterThanOrEqual(220); // carriage top stays in the content area
    }
  });

  it("moves continuously (no jumps) and keeps a bounded trail", () => {
    for (let f = 0; f < 97; f += 0.5) {
      const a = tipAt(f), b = tipAt(f + 0.5);
      expect(Math.hypot(b.x - a.x, b.y - a.y)).toBeLessThan(30);
    }
    expect(trailPoints(5)).toHaveLength(0);
    expect(trailPoints(60).length).toBeLessThanOrEqual(TIMING.trailFrames * 2 + 1);
  });
});

const prepared = fileURLToPath(new URL("../public/prepared/current/render-manifest.json", import.meta.url));

describe.skipIf(!existsSync(prepared))("prepared pilot manifest (present after asset preparation)", () => {
  it("validates and matches the pilot timeline", () => {
    const manifest = parseManifest(JSON.parse(readFileSync(prepared, "utf-8")));
    expect(manifest.video).toMatchObject({ width: 1080, height: 1920, fps: 30 });
    expect(manifest.video.duration_in_frames).toBe(Math.ceil(manifest.video.narration_duration_seconds * 30 - 1e-6));
    const first = manifest.scenes[0]!;
    expect([first.scene_id, first.start_frame, first.end_frame]).toEqual(["scene-01", 0, 98]);
    expect(first.beats[0]!.on_screen_text).toContain("Where to move?");
    expect(manifest.captions.items.every((c) => c.lines.length <= 2)).toBe(true);
  });
});
