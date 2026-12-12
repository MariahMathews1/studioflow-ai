import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { afterAll, describe, expect, it } from "vitest";
import { prepareComposition } from "../src/composition/prepare";
import { validateComposition } from "../src/composition/validate";

const root = path.resolve("..");
const temporary = mkdtempSync(path.join(tmpdir(), "studioflow-scene-sequence-"));
afterAll(() => rmSync(temporary, { recursive: true, force: true }));
function demo(failure: boolean) {
  const out = execFileSync(path.join(root, ".venv/bin/python"), ["-m", "scripts.visual_composition",
    "--data-dir", temporary, "scene-demo", ...(failure ? ["--failure-middle"] : [])], { cwd: root, encoding: "utf8" });
  const result = JSON.parse(out);
  const props = JSON.parse(readFileSync(result.renderer_input, "utf8"));
  return { result, props, prepared: prepareComposition(props.composition, props.outline) };
}
const successful = demo(false);
const replaced = demo(true);

describe("scene orchestration -> exact generic renderer props", () => {
  it("validates all six independently generated scenes with the full TypeScript rules", () => {
    expect(validateComposition(successful.props.composition, successful.props.outline).issues).toEqual([]);
    expect(successful.prepared.timeline.totalFrames).toBe(2160);
    expect(successful.prepared.timeline.scenes).toHaveLength(6);
  });
  it("accepts a deliberate middle-scene replacement with preserved failure history", () => {
    expect(replaced.result.initial_failure.status).toBe("failed");
    expect(replaced.result.status).toBe("awaiting_human_review");
    expect(replaced.result.maximum_attempted_calls).toBe(7);
    expect(validateComposition(replaced.props.composition, replaced.props.outline).issues).toEqual([]);
    expect(replaced.prepared.timeline.totalFrames).toBe(2160);
  });
  it("namespaces local element IDs and retains explicit development provenance", () => {
    const ids = successful.prepared.composition.scenes.flatMap((s) => s.elements.map((e) => e.element_id));
    expect(new Set(ids).size).toBe(ids.length);
    expect(successful.prepared.composition.is_synthetic_test_data).toBe(true);
    expect(successful.prepared.composition.notice).toContain("UNSUITABLE FOR PUBLICATION");
    expect(successful.result.publication_status).toBe("not_authorized");
  });
  it("rejects missing scenes, mismatched beats and caption-area intrusion", () => {
    const original = successful.props;
    const missing = structuredClone(original.composition);
    missing.scenes.pop();
    expect(() => prepareComposition(missing, original.outline)).toThrow();
    const wrongBeat = structuredClone(original.composition);
    wrongBeat.scenes[0].elements[0].animations[0].beat_id = "scene-02-beat-01";
    expect(() => prepareComposition(wrongBeat, original.outline)).toThrow();
    const intrusion = structuredClone(original.composition);
    intrusion.scenes[0].elements[0].box.y = 1400;
    expect(() => prepareComposition(intrusion, original.outline)).toThrow();
  });
});
