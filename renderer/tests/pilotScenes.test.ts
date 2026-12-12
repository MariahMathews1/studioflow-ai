import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { parseManifest } from "../src/data/schema";
import { PILOT_COMPOSITIONS, PILOT_SCRIPT_ID } from "../src/scenes/pilot/compositions";
import {
  FINAL_MARK_ROWS, LAYER_COUNT, MARKS, MODEL, POSES, PANEL, STACK_POSES, layerHeight, layerMidY, mixPose, profileShape,
} from "../src/scenes/pilot/scene02Config";
import { CORNERS, GRID, markerAt, routeProgress, sideProgress } from "../src/scenes/pilot/scene03Config";
import type { LocalBeat } from "../src/storyboard/beats";
import { resolveComposition } from "../src/storyboard/resolve";
import { ISO_TILT } from "../src/motion/geometry";

const CONTENT = { left: 72, right: 1008, top: 220, bottom: 1280 };
const beat = (start: number, end: number): LocalBeat =>
  ({ id: "b", component: "path_tracing", start, end, duration: end - start, onScreenText: [] });

describe("scene 02 geometry", () => {
  it("keeps the model profile smooth and bounded", () => {
    for (let t = 0; t <= 1; t += 0.01) {
      expect(profileShape(t)).toBeGreaterThan(0.45);
      expect(profileShape(t)).toBeLessThanOrEqual(0.96 + 1e-9);
      expect(Math.abs(profileShape(t + 0.01) - profileShape(t))).toBeLessThan(0.05);
    }
  });

  it("keeps panels, stacks and marks inside the content safe area in every pose", () => {
    for (const pose of [POSES.intro, POSES.flow]) {
      expect(pose.x - (PANEL.width * pose.scale) / 2).toBeGreaterThanOrEqual(CONTENT.left);
      expect(pose.x + (PANEL.width * pose.scale) / 2).toBeLessThanOrEqual(CONTENT.right);
      expect(pose.y - (PANEL.height * pose.scale) / 2).toBeGreaterThanOrEqual(CONTENT.top);
      expect(pose.y + (PANEL.height * pose.scale) / 2).toBeLessThanOrEqual(CONTENT.bottom);
    }
    for (let t = 0; t <= 1; t += 0.1) {
      const pose = mixPose(STACK_POSES.emerge, STACK_POSES.exploded, t);
      const maxRadius = 0.96 * MODEL.radius * pose.scale;
      const top = pose.baseY - LAYER_COUNT * layerHeight(pose) - (LAYER_COUNT - 1) * pose.gap - maxRadius * ISO_TILT;
      expect(top).toBeGreaterThanOrEqual(CONTENT.top + 300); // clear of the beat 3 heading
      expect(pose.baseY + maxRadius * ISO_TILT).toBeLessThanOrEqual(CONTENT.bottom);
      expect(pose.cx - maxRadius).toBeGreaterThanOrEqual(CONTENT.left);
    }
    expect(MARKS.x + MARKS.width).toBeLessThanOrEqual(CONTENT.right);
  });

  it("aligns one instruction row with each exploded layer, bottom to top", () => {
    expect(FINAL_MARK_ROWS).toHaveLength(LAYER_COUNT);
    FINAL_MARK_ROWS.forEach((row, i) => {
      expect(row.y).toBe(layerMidY(STACK_POSES.exploded, i));
      if (i > 0) expect(row.y).toBeLessThan(FINAL_MARK_ROWS[i - 1]!.y);
    });
  });
});

describe("scene 03 illustrative route", () => {
  const trace = beat(192, 263);
  const close = beat(263, 321);

  it("is a square on grid intersections inside the grid", () => {
    const sides = CORNERS.map((c, i) => Math.hypot(CORNERS[(i + 1) % 4]!.x - c.x, CORNERS[(i + 1) % 4]!.y - c.y));
    expect(new Set(sides).size).toBe(1);
    for (const c of CORNERS) {
      expect((c.x - GRID.x) % GRID.cell).toBe(0);
      expect((c.y - GRID.y) % GRID.cell).toBe(0);
      expect(c.x).toBeGreaterThan(GRID.x);
      expect(c.x).toBeLessThan(GRID.x + GRID.width);
    }
  });

  it("traces three sides in the trace beat and closes in the next, continuously", () => {
    expect(sideProgress(trace.start, trace, close)).toEqual([0, 0, 0, 0]);
    expect(sideProgress(trace.end - 1, trace, close).slice(0, 3)).toEqual([1, 1, 1]);
    expect(sideProgress(close.start, trace, close)).toEqual([1, 1, 1, 0]);
    expect(markerAt(sideProgress(close.start, trace, close))).toEqual(CORNERS[3]);
    expect(sideProgress(close.end - 1, trace, close)).toEqual([1, 1, 1, 1]);
    expect(markerAt([1, 1, 1, 1])).toEqual(CORNERS[0]);
    let last = 0;
    let previous = markerAt(sideProgress(trace.start, trace, close));
    for (let f = trace.start; f < close.end; f += 0.25) {
      const sides = sideProgress(f, trace, close);
      const traced = routeProgress(sides);
      expect(traced).toBeGreaterThanOrEqual(last - 1e-12);
      last = traced;
      const point = markerAt(sides);
      expect(Math.hypot(point.x - previous.x, point.y - previous.y)).toBeLessThan(40); // no jumps
      previous = point;
    }
  });
});

const prepared = fileURLToPath(new URL("../public/prepared/current/render-manifest.json", import.meta.url));

describe.skipIf(!existsSync(prepared))("prepared pilot manifest: scenes 02–03", () => {
  const manifest = parseManifest(JSON.parse(readFileSync(prepared, "utf-8")));

  it("has the storyboard beat boundaries the compositions were built for", () => {
    const frames = (id: string) => {
      const scene = manifest.scenes.find((s) => s.scene_id === id)!;
      return [scene.start_frame, ...scene.beats.map((b) => b.end_frame)];
    };
    expect(frames("scene-02")).toEqual([98, 249, 337, 419]);
    expect(frames("scene-03")).toEqual([419, 510, 611, 682, 740]);
    expect(frames("scene-04")).toEqual([740, 843, 912, 980, 1106, 1175, 1251]);
    expect(frames("scene-05")).toEqual([1251, 1332, 1441, 1522, 1576, 1671, 1746]);
    expect(frames("scene-06")).toEqual([1746, 1878, 1970, 2036, 2154, 2194]);
    expect(manifest.scenes.at(-1)!.end_frame).toBe(manifest.video.duration_in_frames);
    expect(manifest.identity.script_id).toBe(PILOT_SCRIPT_ID);
  });

  it("composes every pilot scene (no placeholders remain)", () => {
    const resolved = manifest.scenes.map((scene) =>
      resolveComposition(PILOT_COMPOSITIONS, scene, manifest.identity.script_id).composition !== null);
    expect(resolved).toEqual([true, true, true, true, true, true]);
  });
});
