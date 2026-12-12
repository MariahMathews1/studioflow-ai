import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { z } from "zod";
import { colors, storyboardPalette, typography, video } from "../src/design/tokens";
import * as graphics from "../src/graphics";
import { easings } from "../src/motion/easing";
import { CATALOG } from "../src/composition/catalog";
import { StoryboardOutline, VisualComposition } from "../src/composition/schema.generated";
import { headlineLines, parseComposition, validateComposition } from "../src/composition/validate";
import { COMPONENT_TYPES } from "../src/storyboard/components";
import { fixtureManifest } from "./fixture";

const contracts = (path: string) => fileURLToPath(new URL(`../../contracts/visual/${path}`, import.meta.url));
const readJson = (path: string): any => JSON.parse(readFileSync(contracts(path), "utf-8"));
const EXAMPLES = readdirSync(contracts("examples")).filter((f) => f.endsWith(".composition.json"))
  .map((f) => f.replace(".composition.json", "")).sort();

/* --------------------------------------- canonical JSON Schema comparison */

type Json = any;
const KEYS = ["const", "enum", "minimum", "maximum", "exclusiveMinimum", "minLength", "maxLength", "pattern", "format",
  "minItems", "maxItems", "default", "additionalProperties", "required"] as const;

/** Reduce a JSON Schema node to the constraints that matter, resolving $refs, so two generators compare. */
function canonical(node: Json, defs: Record<string, Json>): Json {
  if (node.$ref) {
    const { $ref, ...rest } = node;
    return canonical({ ...defs[$ref.split("/").pop()], ...rest }, defs);
  }
  const out: Json = {};
  const alternatives = node.anyOf ?? node.oneOf;
  if (alternatives) out.alternatives = alternatives.map((a: Json) => JSON.stringify(canonical(a, defs))).sort();
  if (node.type && node.const === undefined) out.type = node.type;
  for (const key of KEYS) {
    if (node[key] === undefined) continue;
    if (key === "pattern" && node.format === "uuid") continue;
    out[key] = key === "enum" || key === "required" ? [...node[key]].sort() : node[key];
  }
  if (node.items) out.items = canonical(node.items, defs);
  if (node.properties) {
    out.properties = Object.fromEntries(Object.keys(node.properties).sort()
      .map((k) => [k, canonical(node.properties[k], defs)]));
  }
  return out;
}

describe("Python and TypeScript schemas agree", () => {
  for (const [name, file, schema] of [
    ["VisualComposition", "visual-composition.v1.schema.json", VisualComposition],
    ["StoryboardOutline", "storyboard-outline.v1.schema.json", StoryboardOutline],
  ] as const) {
    it(`generated Zod ${name} is structurally identical to the Pydantic JSON Schema`, () => {
      const python = readJson(file);
      const zod = z.toJSONSchema(schema, { io: "input" }) as Json;
      expect(canonical(zod, zod.$defs ?? {})).toEqual(canonical(python, python.$defs ?? {}));
    });
  }

  it("catalog covers exactly the storyboard component vocabulary", () => {
    expect(Object.keys(CATALOG.components)).toEqual([...COMPONENT_TYPES]);
    expect(CATALOG.composition_schema).toBe("studioflow.visual-composition.v1");
  });

  it("advertises only primitives the renderer exports", () => {
    for (const entry of Object.values(CATALOG.components)) {
      expect(entry.generic_rendering).toBe("implemented");
      for (const primitive of entry.renderer_primitives) expect(graphics).toHaveProperty(primitive);
      for (const op of entry.entrance_operations) expect(entry.operations).toHaveProperty(op);
      for (const op of Object.keys(entry.operations)) expect(CATALOG.operations).toHaveProperty(op);
    }
  });

  it("matches the renderer design tokens, easings and safe areas", () => {
    expect(CATALOG.canvas).toMatchObject(video);
    expect(CATALOG.canvas.content_safe_area).toEqual(fixtureManifest().safe_areas.content);
    expect(CATALOG.canvas.caption_reserved_area).toEqual(fixtureManifest().safe_areas.captions);
    expect(CATALOG.text_styles).toEqual({ display: typography.display.size, heading: typography.heading.size,
      body: typography.body.size });
    const { background: _b, surface: _s, ...roles } = storyboardPalette;
    expect(CATALOG.color_roles).toEqual(roles);
    expect(colors.line).toBeDefined();
    const camel = (s: string) => s.replace(/_([a-z])/g, (_, c: string) => c.toUpperCase());
    for (const easing of CATALOG.easings) expect(easings).toHaveProperty(camel(easing));
  });
});

/* -------------------------------------------------------------- fixtures */

function patch(doc: Json, sets: [Json[], Json][] = [], deletes: Json[][] = []): Json {
  for (const [path, value] of sets) {
    let target = doc;
    for (const key of path.slice(0, -1)) target = target[key];
    target[path[path.length - 1]] = value;
  }
  for (const path of deletes) {
    let target = doc;
    for (const key of path.slice(0, -1)) target = target[key];
    delete target[path[path.length - 1]];
  }
  return doc;
}

describe("example compositions", () => {
  it("includes the seven demonstrations, all marked synthetic", () => {
    expect(EXAMPLES).toEqual(["animated-text", "flow-diagram", "layers-and-code", "lidar-synthetic", "speed-graph", "square-path",
      "technical-illustration"]);
  });

  for (const name of EXAMPLES) {
    it(`${name} validates against its storyboard outline`, () => {
      const composition = readJson(`examples/${name}.composition.json`);
      const result = validateComposition(composition, readJson(`examples/${name}.outline.json`));
      expect(result.issues).toEqual([]);
      expect(result.composition!.is_synthetic_test_data).toBe(true);
      expect(result.composition!.notice).toContain("SYNTHETIC TEST DATA");
      // Serialization round trip: the parsed (defaults filled) form is itself valid and stable.
      const again = validateComposition(JSON.stringify(result.composition));
      expect(again.ok).toBe(true);
      expect(again.composition).toEqual(result.composition);
    });
  }

  it("catalog examples are valid elements", () => {
    for (const [type, entry] of Object.entries(CATALOG.components)) {
      const composition = readJson("examples/animated-text.composition.json");
      composition.scenes[0].elements = [entry.example];
      const result = validateComposition(composition);
      expect(result.issues, type).toEqual([]);
    }
  });
});

describe("invalid compositions (shared with the Python tests)", () => {
  const { cases } = readJson("fixtures/invalid-cases.json");
  it("has a broad shared corpus", () => expect(cases.length).toBeGreaterThanOrEqual(40));
  for (const c of cases) {
    it(`${c.name} -> ${c.expect.join(", ")}`, () => {
      const composition = patch(readJson(`examples/${c.example}.composition.json`), c.set, c.delete);
      const outline = patch(readJson(`examples/${c.example}.outline.json`), c.outline_set);
      expect(validateComposition(composition, c.with_outline ? outline : null).codes).toEqual(c.expect);
    });
  }
});

describe("parsing", () => {
  it("rejects non-finite numbers and unknown top-level fields", () => {
    const composition = readJson("examples/square-path.composition.json");
    composition.scenes[0].elements[1].component.points[0].x = Number.POSITIVE_INFINITY;
    expect(parseComposition(composition).issues.map((i) => i.code)).toEqual(["schema"]);
    const extra = { ...readJson("examples/square-path.composition.json"), script: "alert(1)" };
    expect(validateComposition(extra).codes).toEqual(["schema"]);
  });

  it("estimates headline wrapping deterministically", () => {
    expect(headlineLines("From file to motion", 104, 936)).toBe(2);
    expect(headlineLines("Supercalifragilistic", 104, 300)).toBeNull();
  });
});
