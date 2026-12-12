import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { parseManifest } from "../src/data/schema";
import { codeLength, revealTokens, templateTokens } from "../src/graphics/code";
import { trapezoidProfile } from "../src/motion/curves";
import { PILOT_COMPOSITIONS } from "../src/scenes/pilot/compositions";
import { AXES3, CODE, DIAGRAMS, REFERENCE_X, axisPoint, samplePoint } from "../src/scenes/pilot/scene04Config";
import { GRAPH, HEIGHT_T, MOVE, PROFILE, SLOPE_SPAN, STEPS, moveAt } from "../src/scenes/pilot/scene05Config";
import { CHAIN, MACHINES, POSITION_TRACK, stepPosition } from "../src/scenes/pilot/scene06Config";
import { checkBinding } from "../src/storyboard/resolve";

const CONTENT = { left: 72, right: 1008, top: 220, bottom: 1280 };

describe("illustrative speed profile", () => {
  const p = trapezoidProfile(0.3, 0.7);

  it("starts and ends at rest, peaks at 1 and is continuous", () => {
    expect(p.speed(0)).toBe(0);
    expect(p.speed(1)).toBe(0);
    expect(p.speed(0.5)).toBe(1);
    for (let t = 0; t < 1; t += 0.001) expect(Math.abs(p.speed(t + 0.001) - p.speed(t))).toBeLessThan(0.01);
  });

  it("has slope equal to the derivative of speed (acceleration) and position equal to its integral", () => {
    const h = 1e-5;
    for (const t of [0.05, 0.2, 0.45, 0.6, 0.8, 0.95]) {
      expect((p.speed(t + h) - p.speed(t - h)) / (2 * h)).toBeCloseTo(p.slope(t), 4);
    }
    let integral = 0;
    const n = 20000;
    for (let i = 0; i < n; i += 1) integral += p.speed((i + 0.5) / n) / n;
    for (const t of [0.1, 0.3, 0.5, 0.9]) {
      let partial = 0;
      const m = Math.round(t * n);
      for (let i = 0; i < m; i += 1) partial += p.speed((i + 0.5) / n) / n;
      expect(p.position(t)).toBeCloseTo(partial / integral, 4);
    }
    expect(p.position(0)).toBe(0);
    expect(p.position(1)).toBeCloseTo(1, 12);
  });

  it("rejects inconsistent phase boundaries", () => {
    expect(() => trapezoidProfile(0, 0.5)).toThrow();
    expect(() => trapezoidProfile(0.6, 0.4)).toThrow();
    expect(() => trapezoidProfile(0.3, 1)).toThrow();
  });
});

describe("code snippet tokens", () => {
  const tokens = templateTokens("G1 [X] [Y] [Z] [E] [F]");

  it("tokenizes the symbolic template into a keyword and keyed fields", () => {
    expect(tokens.map((t) => t.key)).toEqual(["G1", "X", "Y", "Z", "E", "F"]);
    expect(tokens.map((t) => t.tone)).toEqual(["keyword", "field", "field", "field", "field", "field"]);
  });

  it("types left to right, token by token, until complete", () => {
    const total = codeLength([tokens]);
    expect(total).toBe("G1 [X] [Y] [Z] [E] [F]".length);
    expect(revealTokens([tokens], 0)).toEqual([[0, 0, 0, 0, 0, 0]]);
    expect(revealTokens([tokens], 4)).toEqual([[2, 1, 0, 0, 0, 0]]);
    expect(revealTokens([tokens], total)).toEqual([tokens.map((t) => t.text.length)]);
    let last = -1;
    for (let c = 0; c <= total; c += 1) {
      const shown = revealTokens([tokens], c)[0]!.reduce((a, b) => a + b, 0);
      expect(shown).toBeGreaterThanOrEqual(last);
      last = shown;
    }
  });
});

describe("scene 04 geometry", () => {
  it("places the sample point consistently with its axis components", () => {
    const { floor, point } = samplePoint();
    const x = axisPoint("X", AXES3.sample.X), y = axisPoint("Y", AXES3.sample.Y);
    expect(floor.x).toBeCloseTo(x.x + y.x - AXES3.origin.x, 9);
    expect(floor.y).toBeCloseTo(x.y + y.y - AXES3.origin.y, 9);
    expect(floor.y - point.y).toBeCloseTo(AXES3.sample.Z * AXES3.length, 9);
    expect(axisPoint("Z", 1.16).y - 40).toBeGreaterThan(CODE.headerY + 200); // Z label clears the template
  });

  it("uses the same three reference points on both diagrams, ordered origin < current < target", () => {
    expect(REFERENCE_X.origin).toBeLessThan(REFERENCE_X.current);
    expect(REFERENCE_X.current).toBeLessThan(REFERENCE_X.target);
    expect(DIAGRAMS.map((d) => d.from)).toEqual(["origin", "current"]);
    for (const d of DIAGRAMS) {
      expect(d.panelY).toBeGreaterThanOrEqual(CONTENT.top + 200);
      expect(d.panelY + 330).toBeLessThanOrEqual(CONTENT.bottom);
    }
  });
});

describe("scene 05 coordinated move and graph", () => {
  it("advances X and Y by the same fraction at every instant, so both axes arrive together", () => {
    const dx = MOVE.target.x - MOVE.start.x, dy = MOVE.target.y - MOVE.start.y;
    expect(Math.abs(dx)).not.toBeCloseTo(Math.abs(dy), 0); // different distances per axis
    for (let u = 0; u <= 1; u += 0.01) {
      const { x, y } = moveAt(u);
      expect((x - MOVE.start.x) / dx).toBeCloseTo((y - MOVE.start.y) / dy, 9);
    }
    expect(moveAt(1).point.x).toBeCloseTo(MOVE.target.x, 9);
    expect(moveAt(1).point.y).toBeCloseTo(MOVE.target.y, 9);
  });

  it("shows speed on the constant section and slope only within the acceleration phase", () => {
    expect(HEIGHT_T).toBeGreaterThan(PROFILE.accelEnd);
    expect(HEIGHT_T).toBeLessThan(PROFILE.decelStart);
    expect(SLOPE_SPAN.t0).toBeGreaterThanOrEqual(0);
    expect(SLOPE_SPAN.t1).toBeLessThanOrEqual(PROFILE.accelEnd);
    const rises = STEPS.map(([a, b]) => PROFILE.speed(b) - PROFILE.speed(a));
    for (const rise of rises) expect(rise).toBeCloseTo(rises[0]!, 9); // equal time → equal speed change
    expect(GRAPH.y).toBeGreaterThan(CONTENT.top + 250);
    expect(GRAPH.y + GRAPH.height + 70).toBeLessThanOrEqual(CONTENT.bottom);
  });
});

describe("scene 06 outputs, machines and chain", () => {
  it("moves the stepper position in discrete, monotonic steps", () => {
    const seen = new Set<number>();
    let last = -Infinity;
    for (let i = 0; i <= 100; i += 1) {
      const x = stepPosition((i / 100) * POSITION_TRACK.targetStep);
      expect(x).toBeGreaterThanOrEqual(last);
      last = x;
      seen.add(x);
    }
    expect(seen.size).toBe(POSITION_TRACK.targetStep + 1);
  });

  it("gives the two machines distinct paths inside their own outlines", () => {
    expect(MACHINES).toHaveLength(2);
    for (const machine of MACHINES) {
      for (const p of [...machine.path, ...machine.outline.flat()]) {
        expect(p.x).toBeGreaterThanOrEqual(0); expect(p.x).toBeLessThanOrEqual(1);
        expect(p.y).toBeGreaterThanOrEqual(0); expect(p.y).toBeLessThanOrEqual(1);
      }
      expect(machine.box.x).toBeGreaterThanOrEqual(CONTENT.left);
      expect(machine.box.x + machine.box.width).toBeLessThanOrEqual(CONTENT.right);
    }
    expect(JSON.stringify(MACHINES[0]!.path)).not.toEqual(JSON.stringify(MACHINES[1]!.path));
  });

  it("keeps all four chain stages inside the upper safe area", () => {
    expect(CHAIN.centers).toHaveLength(4);
    expect(CHAIN.centers[0]! - CHAIN.height / 2).toBeGreaterThanOrEqual(CONTENT.top);
    expect(CHAIN.centers[3]! + CHAIN.height / 2).toBeLessThanOrEqual(CONTENT.bottom - 150);
  });
});

const prepared = fileURLToPath(new URL("../public/prepared/current/render-manifest.json", import.meta.url));

describe.skipIf(!existsSync(prepared))("prepared pilot manifest: scenes 04–06", () => {
  const manifest = parseManifest(JSON.parse(readFileSync(prepared, "utf-8")));
  const scene = (id: string) => manifest.scenes.find((s) => s.scene_id === id)!;

  it("carries the on-screen text the compositions read", () => {
    expect(scene("scene-04").beats[0]!.on_screen_text).toEqual(["Klipper example", "G1 [X] [Y] [Z] [E] [F]"]);
    expect(scene("scene-05").beats[1]!.on_screen_text).toContain("Marlin example");
    expect(scene("scene-06").beats[4]!.on_screen_text[1]).toMatch(/→\s*Motor motion$/);
  });

  it("falls back to a placeholder if a pilot scene's beats are retimed too short or reordered", () => {
    const binding = PILOT_COMPOSITIONS.find((c) => c.binding.sceneId === "scene-05")!.binding;
    const short = structuredClone(scene("scene-05"));
    short.beats[3]!.end_frame = short.beats[3]!.start_frame + 20;
    expect(checkBinding(binding, short, manifest.identity.script_id)).toMatchObject({ ok: false });
    const swapped = structuredClone(scene("scene-06"));
    [swapped.beats[0], swapped.beats[1]] = [swapped.beats[1]!, swapped.beats[0]!];
    const b6 = PILOT_COMPOSITIONS.find((c) => c.binding.sceneId === "scene-06")!.binding;
    expect(checkBinding(b6, swapped, manifest.identity.script_id)).toMatchObject({ ok: false });
  });
});
