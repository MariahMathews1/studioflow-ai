import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { afterAll, describe, expect, it } from "vitest";
import { prepareComposition } from "../src/composition/prepare";
import { elementState } from "../src/composition/timeline";
import { renderElement } from "../src/composition/adapters";
import { validateComposition } from "../src/composition/validate";

// Execute the actual offline agent CLI in another process, then validate its exact
// saved renderer input, rather than reusing a separately hand-authored TS fixture.
const root = path.resolve("..");
const temporary = mkdtempSync(path.join(tmpdir(), "studioflow-visual-agent-"));
afterAll(() => rmSync(temporary, { recursive: true, force: true }));
function generate(scenes: number) {
  const stdout = execFileSync(path.join(root, ".venv/bin/python"), ["-m", "scripts.visual_composition",
    "--data-dir", temporary, "demo", "--scenes", String(scenes)], { cwd: root, encoding: "utf8" });
  const result = JSON.parse(stdout) as { renderer_input: string; result_file: string };
  const props = JSON.parse(readFileSync(result.renderer_input, "utf8")) as { composition: unknown; outline: unknown };
  return { result, props, prepared: prepareComposition(props.composition, props.outline) };
}
const single = generate(1);
const six = generate(6);

describe("Python VisualCompositionAgent -> exact generic renderer input", () => {
  it("passes matching TypeScript structure and cross-field rules", () => {
    expect(validateComposition(single.props.composition, single.props.outline).issues).toEqual([]);
    expect(single.prepared.timeline.totalFrames).toBe(360);
    expect(single.prepared.composition.is_synthetic_test_data).toBe(true);
    expect(single.prepared.composition.notice).toContain("UNSUITABLE FOR PUBLICATION");
  });
  it("preserves six-scene coverage and authoritative beat durations", () => {
    expect(validateComposition(six.props.composition, six.props.outline).issues).toEqual([]);
    expect(six.prepared.timeline.scenes).toHaveLength(6);
    expect(six.prepared.timeline.totalFrames).toBe(2160);
  });
  it("draws every generated component through existing adapters", () => {
    const scene = single.prepared.timeline.scenes[0]!;
    for (const element of single.prepared.composition.scenes[0]!.elements) {
      const frame = element.animations[0]!.beat_id.endsWith("04") ? 300 : 240;
      const state = elementState(element, scene, frame);
      const drawn = renderElement({ element, state, frame, fps: 30, id: `test-${element.element_id}` });
      const svg = drawn.svg ? renderToStaticMarkup(<svg>{drawn.svg}</svg>) : "";
      const html = drawn.html ? renderToStaticMarkup(<>{drawn.html}</>) : "";
      expect(svg.length + html.length).toBeGreaterThan(0);
    }
  });
  it("fails clearly if an exported identity is tampered with", () => {
    const composition = JSON.parse(JSON.stringify(single.props.composition));
    composition.identity.script_sha256 = "f".repeat(64);
    expect(() => prepareComposition(composition, single.props.outline)).toThrow();
  });
  it("keeps the saved record pending human review and unauthorized", () => {
    const record = JSON.parse(readFileSync(single.result.result_file, "utf8"));
    expect(record.human_review_status).toBe("pending");
    expect(record.visual_fact_check_status).toBe("not_fact_checked");
    expect(record.publication_status).toBe("not_authorized");
  });
});
