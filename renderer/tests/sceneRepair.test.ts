import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { validateComposition } from "../src/composition/validate";

/* Phase 5.4.2: the offline repair corpus is shared with tests/test_scene_repair.py.
   The Python repair accepts a scene only on its validator's verdict; the renderer
   must reach exactly the same verdict on every stage of the repair. */
const corpus = JSON.parse(readFileSync(fileURLToPath(
  new URL("../../contracts/visual/fixtures/scene-repair-cases.json", import.meta.url)), "utf-8"));

describe("offline scene repair parity (shared with Python)", () => {
  it("covers failure, partial repair and accepted human edit", () => {
    expect(corpus.cases.map((c: any) => c.expect.length === 0)).toEqual([false, false, false, true]);
  });
  for (const c of corpus.cases) {
    it(`${c.name} -> ${c.expect.join(", ") || "valid"}`, () => {
      const result = validateComposition(c.composition, corpus.outline);
      expect(result.codes).toEqual(c.expect);
      expect(result.ok).toBe(c.expect.length === 0);
    });
  }
  it("names the uncovered final beat", () => {
    const result = validateComposition(corpus.cases[1].composition, corpus.outline);
    expect(result.issues.map((i: any) => i.message)).toEqual(["scene-05-beat-05 needs a animated_text element animated in it."]);
  });
});
