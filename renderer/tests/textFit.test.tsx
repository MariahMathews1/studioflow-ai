import { execFileSync } from "node:child_process";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { prepareComposition } from "../src/composition/prepare";
import { validateComposition } from "../src/composition/validate";
import { renderElement } from "../src/composition/adapters";
import { elementState } from "../src/composition/timeline";

const root = path.resolve("..");
const cases = JSON.parse(execFileSync(path.join(root, ".venv/bin/python"), ["-c",
  "import json; from tests.test_text_fit import cross_language_cases; print(json.dumps(cross_language_cases()))"],
  { cwd: root, encoding: "utf8" })) as { original: unknown; composition: unknown; outline: unknown; adjustments: unknown[] }[];

describe("Python text-fit adjustment -> unchanged TypeScript rules and adapters", () => {
  for (const [index, item] of cases.entries()) {
    it(`rejects the original overflow and renders corrected fixture ${index}`, () => {
      expect(validateComposition(item.original, item.outline).issues.map((i) => i.code)).toContain("text_does_not_fit");
      expect(validateComposition(item.composition, item.outline).issues).toEqual([]);
      expect(item.adjustments.length).toBeGreaterThan(0);
      const prepared = prepareComposition(item.composition, item.outline);
      const scene = prepared.timeline.scenes[0]!;
      const element = prepared.composition.scenes[0]!.elements[0]!;
      const drawn = renderElement({ element, state: elementState(element, scene, 90), frame: 90, fps: 30, id: `fit-${index}` });
      const svg = drawn.svg ? renderToStaticMarkup(<svg>{drawn.svg}</svg>) : "";
      const html = drawn.html ? renderToStaticMarkup(<>{drawn.html}</>) : "";
      expect(svg.length + html.length).toBeGreaterThan(0);
      if (element.component.type === "code_snippet") expect(element.component.font_px).toBeGreaterThanOrEqual(44);
    });
  }
});
