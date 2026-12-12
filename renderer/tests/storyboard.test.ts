import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { localBeatIndex, localBeats, atFraction, beatText } from "../src/storyboard/beats";
import { COMPONENT_SUPPORT, COMPONENT_TYPES, isImplemented } from "../src/storyboard/components";
import { COMPONENT_IMPLEMENTATIONS, missingImplementations } from "../src/storyboard/registry";
import { checkBinding, resolveComposition, type SceneBinding } from "../src/storyboard/resolve";
import { fixtureManifest } from "./fixture";

describe("component registry", () => {
  it("mirrors the Python storyboard ComponentType vocabulary exactly", () => {
    const contracts = readFileSync(
      fileURLToPath(new URL("../../studioflow_ai/storyboard/contracts.py", import.meta.url)), "utf-8");
    const block = /ComponentType = Literal\[([\s\S]*?)\]/.exec(contracts)![1]!;
    const python = [...block.matchAll(/"([a-z_]+)"/g)].map((m) => m[1]);
    expect([...COMPONENT_TYPES]).toEqual(python);
  });

  it("gives every implemented type real React primitives and planned types none", () => {
    expect(missingImplementations()).toEqual([]);
    for (const type of COMPONENT_TYPES) {
      const support = COMPONENT_SUPPORT[type];
      if (support.status === "implemented") {
        expect(Object.keys(COMPONENT_IMPLEMENTATIONS[type as keyof typeof COMPONENT_IMPLEMENTATIONS])).toEqual(
          [...support.primitives]);
        expect(support.requiredConfig.length).toBeGreaterThan(0);
      } else {
        expect(support.primitives).toHaveLength(0);
        expect(type in COMPONENT_IMPLEMENTATIONS).toBe(false);
      }
    }
    expect(isImplemented("path_tracing")).toBe(true);
    expect(isImplemented("motion_graph")).toBe(true);
    expect(COMPONENT_TYPES.every((type) => isImplemented(type))).toBe(true);
    expect(isImplemented("not_a_component")).toBe(false);
  });
});

describe("scene-local beats", () => {
  const scene = fixtureManifest().scenes[1]!;

  it("converts beat windows to scene-local frames and selects beats at boundaries", () => {
    const beats = localBeats(scene);
    expect(beats.map((b) => [b.start, b.end, b.duration])).toEqual([[0, 12, 12], [12, 22, 10]]);
    expect(localBeatIndex(beats, 0)).toBe(0);
    expect(localBeatIndex(beats, 11)).toBe(0);
    expect(localBeatIndex(beats, 12)).toBe(1); // end is exclusive
    expect(localBeatIndex(beats, 21)).toBe(1);
    expect(localBeatIndex(beats, 99)).toBe(1); // clamped after the scene
    expect(localBeatIndex(beats, -5)).toBe(0);
    expect(atFraction(beats[1]!, 0.5)).toBe(17);
    expect(beatText(beats[1]!, 0)).toBe("model");
    expect(() => beatText(beats[0]!, 0)).toThrow(/no on-screen text/);
  });
});

describe("composition bindings", () => {
  const manifest = fixtureManifest();
  const scene = manifest.scenes[1]!;
  const script = manifest.identity.script_id;
  const binding: SceneBinding = {
    scriptId: script, sceneId: "scene-02", components: ["layer_stack", "flow_diagram"], minBeatFrames: [10, 10],
  };

  it("accepts only the exact script, scene, components and sufficient beat lengths", () => {
    expect(checkBinding(binding, scene, script)).toEqual({ ok: true });
    const cases: [Partial<SceneBinding>, RegExp][] = [
      [{ scriptId: "other" }, /different script/],
      [{ sceneId: "scene-03" }, /different scene/],
      [{ components: ["flow_diagram", "layer_stack"] }, /differ from the composition/],
      [{ components: ["layer_stack"], minBeatFrames: [10] }, /differ from the composition/],
      [{ minBeatFrames: [10, 11] }, /too short/],
      [{ minBeatFrames: [10] }, /malformed/],
    ];
    for (const [change, reason] of cases) {
      const result = checkBinding({ ...binding, ...change }, scene, script);
      expect(result.ok).toBe(false);
      if (!result.ok) expect(result.reason).toMatch(reason);
    }
  });

  it("refuses components that are not supported, even if the sequence matches", () => {
    const planned = structuredClone(scene);
    planned.beats[0]!.component = "motion_graph";
    const result = checkBinding({ ...binding, components: ["motion_graph", "flow_diagram"] }, planned, script,
      (component) => component !== "motion_graph");
    expect(result).toEqual({ ok: false, reason: "components not implemented: motion_graph" });
    const unknown = structuredClone(scene);
    unknown.beats[0]!.component = "hologram";
    expect(checkBinding(binding, unknown, script).ok).toBe(false);
  });

  it("resolves to a placeholder with reasons when nothing matches", () => {
    const compositions = [{ binding, name: "match" }];
    expect(resolveComposition(compositions, scene, script).composition?.name).toBe("match");
    expect(resolveComposition(compositions, scene, "other-script")).toEqual({
      composition: null, reasons: ["composition belongs to a different script"],
    });
    expect(resolveComposition(compositions, manifest.scenes[0]!, script).reasons).toEqual([
      "no composition is defined for this scene"]);
  });
});
