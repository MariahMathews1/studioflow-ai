/**
 * Deterministic composition validation: the renderer side of
 * studioflow_ai/visual/validation.py. Same rule codes, same float expressions, same
 * catalog limits; shared fixtures (contracts/visual/fixtures) fail the tests on either
 * side if the two disagree. Pure: no React or Remotion imports.
 */
import { CATALOG } from "./catalog";
import { StoryboardOutline, VisualComposition } from "./schema.generated";

export type Issue = { readonly code: string; readonly path: string; readonly message: string };
export type ValidationReport = {
  readonly composition: VisualComposition | null;
  readonly issues: readonly Issue[];
  readonly ok: boolean;
  readonly codes: readonly string[];
};

type Element = VisualComposition["scenes"][number]["elements"][number];
type Rect = readonly [number, number, number, number];
type Pt = { x: number; y: number };
type BoxT = Element["box"];

const M = CATALOG.text_metrics;
const UNSAFE_TEXT = /(:\/\/|\bwww\.|javascript:|vbscript:|data:[a-z]+\/)/i;
const SYNTHETIC_MARKER = "SYNTHETIC TEST DATA";
const COMPONENTS = CATALOG.components;

const chars = (text: string): number => [...text].length;
export const textWidth = (text: string, fontPx: number, em: number = M.average_char_em): number =>
  chars(text) * fontPx * em;

export function headlineLines(text: string, fontPx: number, width: number): number | null {
  const gap = fontPx * M.headline_word_gap_em;
  let lines = 1;
  let line = 0;
  for (const word of text.split(" ")) {
    const w = textWidth(word, fontPx);
    if (w > width) return null;
    if (line === 0) line = w;
    else if (line + gap + w <= width) line = line + gap + w;
    else { lines += 1; line = w; }
  }
  return lines;
}

export function polylineLength(points: readonly (readonly [number, number])[], closed: boolean): number {
  const v = closed && points.length > 1 ? [...points, points[0]!] : [...points];
  let total = 0;
  for (let i = 1; i < v.length; i += 1) total += Math.hypot(v[i]![0] - v[i - 1]![0], v[i]![1] - v[i - 1]![1]);
  return total;
}

const toPx = (box: BoxT, p: Pt): [number, number] => [box.x + p.x * box.width, box.y + p.y * box.height];
const beatNumber = (beatId: string): number => Number(beatId.slice(-2));

class Collector {
  readonly issues: Issue[] = [];

  add(code: string, path: string, message: string): void { this.issues.push({ code, path, message }); }

  place(path: string, [x, y, w, h]: Rect): void {
    const { content_safe_area: content, caption_reserved_area: captions, width, height } = CATALOG.canvas;
    if (x < 0 || y < 0 || x + w > width || y + h > height) {
      this.add("outside_frame", path, "Geometry extends beyond the 1080 x 1920 frame.");
    } else if (x < captions.x + captions.width && captions.x < x + w
      && y < captions.y + captions.height && captions.y < y + h) {
      this.add("caption_safe_area_violation", path, "Geometry overlaps the caption reserved area.");
    } else if (x < content.x || y < content.y || x + w > content.x + content.width
      || y + h > content.y + content.height) {
      this.add("outside_content_safe_area", path, "Geometry leaves the content safe area.");
    }
  }

  label(path: string, [cx, cy]: [number, number], text: string): void {
    const width = textWidth(text, M.label_font_px) + M.label_padding_px;
    if (width > M.label_max_width_px) this.add("text_does_not_fit", path, "Label is wider than the maximum label width.");
    this.place(path, [cx - width / 2, cy - M.label_height_px / 2, width, M.label_height_px]);
  }

  path(path: string, box: BoxT, points: readonly Pt[], closed: boolean): void {
    if (closed && points.length < 3) this.add("degenerate_path", path, "A closed path needs at least three points.");
    else if (polylineLength(points.map((p) => toPx(box, p)), closed) < 1) {
      this.add("degenerate_path", path, "Path has no visible length.");
    }
  }

  unique(path: string, ids: readonly string[]): void {
    if (new Set(ids).size !== ids.length) this.add("duplicate_id", path, "Identifiers must be unique.");
  }
}

/** Component-specific geometry and text checks; returns valid highlight targets (null = any/none). */
function checkComponent(c: Collector, path: string, element: Element): Set<string> | null {
  const { box, component: comp } = element;
  switch (comp.type) {
    case "animated_text": {
      const px = CATALOG.text_styles[comp.text_style];
      const lines = headlineLines(comp.text, px, box.width);
      if (lines === null || lines > M.headline_max_lines
        || lines * px * M.headline_line_height + (lines - 1) * px * M.headline_row_gap_em > box.height) {
        c.add("text_does_not_fit", `${path}.text`, "Headline does not fit its box in three lines.");
      }
      if (comp.emphasis_word !== null && comp.emphasis_word >= comp.text.split(" ").length) {
        c.add("unknown_reference", `${path}.emphasis_word`, "Emphasis word index is beyond the text.");
      }
      return null;
    }
    case "coordinate_grid": {
      if (box.width % comp.cell_px || box.height % comp.cell_px) {
        c.add("invalid_geometry", `${path}.cell_px`, "Cell size must divide the box width and height.");
      }
      if (comp.axes !== null) {
        const anchors = [["x", box.x + box.width - 12, box.y + box.height + 14], ["y", box.x - 54, box.y - 26]] as const;
        for (const [axis, x, y] of anchors) {
          c.place(`${path}.axes.${axis}`, [x, y, textWidth(comp.axes[axis], M.axis_label_font_px), 52]);
        }
      }
      c.unique(`${path}.points`, comp.points.map((p) => p.point_id));
      comp.points.forEach((point, i) => {
        if (point.label === null) return;
        const [x, y] = toPx(box, point.at);
        c.label(`${path}.points.${i}.label`, [x, y - 60], point.label);
      });
      return null;
    }
    case "moving_object":
      if (comp.path.length > 1) c.path(`${path}.path`, box, comp.path, comp.closed);
      return null;
    case "path_tracing":
      c.path(`${path}.points`, box, comp.points, comp.closed);
      return null;
    case "layer_stack": {
      const rim = Math.max(...comp.profile) * box.width / 2 * M.iso_tilt;
      if ((box.height - 2 * rim - (comp.layer_count - 1) * comp.gap_px) / comp.layer_count < M.min_layer_height_px) {
        c.add("box_too_small", `${path}.layer_count`, "Box is too short for these layers and gap.");
      }
      return new Set(Array.from({ length: comp.layer_count }, (_, i) => String(i)));
    }
    case "technical_diagram": {
      const ids = comp.parts.map((p) => p.part_id);
      c.unique(`${path}.parts`, ids);
      comp.parts.forEach((part, i) => {
        const r = part.rect;
        if (r.x + r.width > 1 || r.y + r.height > 1) {
          c.add("invalid_geometry", `${path}.parts.${i}.rect`, "Part rect leaves the unit box.");
        }
        if (part.label !== null && textWidth(part.label, M.label_font_px) + M.stage_label_padding_px > r.width * box.width) {
          c.add("text_does_not_fit", `${path}.parts.${i}.label`, "Part label is wider than the part.");
        }
      });
      comp.connections.forEach((link, i) => {
        if (!ids.includes(link.from_id) || !ids.includes(link.to_id) || link.from_id === link.to_id) {
          c.add("unknown_reference", `${path}.connections.${i}`, "Connection must join two different parts.");
        }
      });
      comp.callouts.forEach((callout, i) => c.label(`${path}.callouts.${i}`, toPx(box, callout.at), callout.text));
      return new Set(ids);
    }
    case "flow_diagram": {
      const ids = comp.stages.map((s) => s.stage_id);
      c.unique(`${path}.stages`, ids);
      const n = comp.stages.length;
      const gap = M.flow_gap_px;
      const [nodeW, nodeH] = comp.direction === "vertical"
        ? [box.width, (box.height - (n - 1) * gap) / n]
        : [(box.width - (n - 1) * gap) / n, box.height];
      if (nodeW < M.flow_min_node_px.width || nodeH < M.flow_min_node_px.height) {
        c.add("box_too_small", `${path}.stages`, "Box is too small for this many stages.");
      }
      comp.stages.forEach((stage, i) => {
        if (textWidth(stage.label, M.stage_label_font_px) + M.stage_label_padding_px > nodeW) {
          c.add("text_does_not_fit", `${path}.stages.${i}.label`, "Stage label is wider than its block.");
        }
      });
      return new Set(ids);
    }
    case "code_snippet": {
      const font = comp.font_px;
      const widest = Math.max(...comp.lines.map((line) =>
        line.reduce((sum, t) => sum + textWidth(t.text, font, M.monospace_char_em) + M.code_token_padding_px, 0)
        + (line.length - 1) * font * M.code_token_gap_em));
      const height = M.code_padding_px.vertical + (comp.caption !== null ? M.code_caption_px : 0)
        + comp.lines.length * font * M.code_line_height;
      if (widest + M.code_padding_px.horizontal > box.width || height > box.height) {
        c.add("text_does_not_fit", `${path}.lines`, "Code does not fit its panel without wrapping.");
      }
      return new Set(comp.lines.flatMap((line) => line.flatMap((t) => (t.key === null ? [] : [t.key]))));
    }
    case "motion_graph": {
      c.unique(`${path}.slopes`, comp.slopes.map((s) => s.slope_id));
      comp.slopes.forEach((slope, i) => {
        if (slope.t0 >= slope.t1) c.add("invalid_geometry", `${path}.slopes.${i}`, "Slope must have t0 < t1.");
      });
      if (comp.trace_from >= 1) c.add("invalid_geometry", `${path}.trace_from`, "trace_from must be below 1.");
      const targets = new Set(comp.slopes.map((s) => s.slope_id));
      if (comp.value_marker !== null) targets.add("value");
      return targets;
    }
    case "labeled_mechanical_illustration": {
      comp.outline.forEach((line, i) => c.path(`${path}.outline.${i}`, box, line, false));
      c.path(`${path}.path`, box, comp.path, false);
      comp.labels.forEach((label, i) => {
        const [x, y] = toPx(box, label.at);
        const width = textWidth(label.text, M.mechanical_label_font_px);
        c.place(`${path}.labels.${i}`, [x - width / 2, y - 40, width, 52]);
      });
      return null;
    }
  }
}

function requirementMissing(element: Element, operation: string): boolean {
  const comp = element.component;
  if (operation === "emphasize" && comp.type === "animated_text") return comp.emphasis_word === null;
  if (operation === "explode") return comp.type === "layer_stack" && comp.gap_px === 0;
  if (operation === "move_along_path" && comp.type === "moving_object") return comp.path.length < 2;
  if (operation === "connect" && comp.type === "technical_diagram") return comp.connections.length === 0;
  if (operation === "reveal_labels") {
    if (comp.type === "coordinate_grid") return comp.points.length === 0;
    if (comp.type === "technical_diagram") return comp.callouts.length === 0;
    if (comp.type === "labeled_mechanical_illustration") return comp.labels.length === 0;
  }
  return false;
}

function checkAnimations(c: Collector, path: string, sceneId: string, element: Element, targets: Set<string> | null): void {
  const entry = COMPONENTS[element.component.type];
  const steps = element.animations;
  steps.forEach((step, k) => {
    const p = `${path}.animations.${k}`;
    if (!(step.operation in entry.operations)) {
      c.add("unsupported_animation", p, `${element.component.type} does not support ${step.operation}.`);
      return;
    }
    if (!step.beat_id.startsWith(`${sceneId}-`)) c.add("unknown_beat", p, "Animation references a beat outside its scene.");
    if (step.start >= step.end) c.add("invalid_animation", p, "Animation start must be before its end.");
    if (step.operation === "highlight") {
      if (step.target === null || (targets !== null && !targets.has(step.target))) {
        c.add("invalid_animation", p, "Highlight needs a target that exists in the component.");
      }
    } else if (step.target !== null) {
      c.add("invalid_animation", p, "Only highlight takes a target.");
    }
    if (requirementMissing(element, step.operation)) {
      c.add("invalid_animation", p, `${step.operation} needs configuration the component lacks.`);
    }
  });
  if (!entry.entrance_operations.includes(steps[0]!.operation)) {
    c.add("missing_entrance", `${path}.animations.0`, "The first step must be an entrance operation.");
  }
  const keys = steps.map((s) => [beatNumber(s.beat_id), s.start] as const);
  const exits = steps.flatMap((s, k) => (s.operation === "exit" ? [k] : []));
  const backwards = keys.some((b, i) => i > 0 && (b[0] < keys[i - 1]![0] || (b[0] === keys[i - 1]![0] && b[1] < keys[i - 1]![1])));
  if (backwards || exits.length > 1 || (exits.length === 1 && exits[0] !== steps.length - 1)) {
    c.add("animation_order", `${path}.animations`, "Steps must be chronological with exit last.");
  }
}

function visibleIn(element: Element, beat: number): boolean {
  const first = beatNumber(element.animations[0]!.beat_id);
  const exits = element.animations.filter((s) => s.operation === "exit");
  const last = exits.length ? beatNumber(exits[exits.length - 1]!.beat_id) : Infinity;
  return first <= beat && beat <= last;
}

const IDENTITY_KEYS = ["storyboard_id", "script_id", "script_sha256", "narration_fingerprint", "narration_sha256"] as const;

function checkOutline(c: Collector, composition: VisualComposition, outline: StoryboardOutline): void {
  if (IDENTITY_KEYS.some((k) => composition.identity[k].toLowerCase() !== outline.identity[k].toLowerCase())) {
    c.add("identity_mismatch", "identity", "Composition does not match the storyboard's script and narration.");
  }
  const expected = outline.scenes.map((s) => s.scene_id);
  const actual = composition.scenes.map((s) => s.scene_id);
  if (actual.length !== expected.length || actual.some((id, i) => id !== expected[i])) {
    c.add("scene_coverage", "scenes", `Scenes must be exactly [${expected.join(", ")}] in order.`);
  }
  const byId = new Map(outline.scenes.map((s) => [s.scene_id, s]));
  composition.scenes.forEach((scene, si) => {
    const board = byId.get(scene.scene_id);
    if (!board) return;
    const beats = new Map(board.beats.map((b) => [b.beat_id, b]));
    const claims = new Set([...board.claim_ids, ...board.beats.flatMap((b) => b.claim_ids)].map((id) => id.toLowerCase()));
    scene.elements.forEach((element, ei) => {
      const path = `scenes.${si}.elements.${ei}`;
      if (element.claim_ids.some((id) => !claims.has(id.toLowerCase()))) {
        c.add("unknown_claim", `${path}.claim_ids`, "Claim IDs must belong to this storyboard scene.");
      }
      element.animations.forEach((step, k) => {
        const beat = beats.get(step.beat_id);
        if (!beat) c.add("unknown_beat", `${path}.animations.${k}`, "Beat is not in this storyboard scene.");
        else if (beat.duration_frames * (step.end - step.start) < 1) {
          c.add("animation_too_short", `${path}.animations.${k}`, "Step window is shorter than a frame.");
        }
      });
    });
    for (const beat of board.beats) {
      if (!scene.elements.some((e) => e.component.type === beat.component
        && e.animations.some((s) => s.beat_id === beat.beat_id))) {
        c.add("beat_component_missing", `scenes.${si}`, `${beat.beat_id} needs a ${beat.component} element animated in it.`);
      }
      if (beat.is_illustrative_example && !scene.elements.some((e) => e.illustrative_label !== null
        && visibleIn(e, beatNumber(beat.beat_id)))) {
        c.add("illustrative_label_missing", `scenes.${si}`,
          `${beat.beat_id} is an illustrative example and needs a visible illustrative label.`);
      }
    }
  });
}

function strings(value: unknown, path = ""): [string, string][] {
  if (typeof value === "string") return [[path, value]];
  if (Array.isArray(value)) return value.flatMap((v, i) => strings(v, `${path}.${i}`));
  if (value && typeof value === "object") {
    return Object.entries(value).flatMap(([k, v]) => strings(v, path ? `${path}.${k}` : k));
  }
  return [];
}

export function checkRules(composition: VisualComposition, outline: StoryboardOutline | null = null): Issue[] {
  const c = new Collector();
  for (const [path, text] of strings(composition)) {
    if (UNSAFE_TEXT.test(text)) c.add("unsafe_text", path, "Text must not contain URLs or script schemes.");
  }
  if (composition.is_synthetic_test_data && (composition.notice === null || !composition.notice.includes(SYNTHETIC_MARKER))) {
    c.add("synthetic_notice_missing", "notice", `Synthetic compositions must say ${SYNTHETIC_MARKER}.`);
  }
  c.unique("scenes", composition.scenes.map((s) => s.scene_id));
  c.unique("scenes.elements", composition.scenes.flatMap((s) => s.elements.map((e) => e.element_id)));
  composition.scenes.forEach((scene, si) => {
    const layers = new Set<number>();
    scene.elements.forEach((element, ei) => {
      const path = `scenes.${si}.elements.${ei}`;
      if (layers.has(element.layer)) c.add("duplicate_layer", `${path}.layer`, "Layers must be unique within a scene.");
      layers.add(element.layer);
      const { box } = element;
      c.place(`${path}.box`, [box.x, box.y, box.width, box.height]);
      const { min_width_px: minW, min_height_px: minH } = COMPONENTS[element.component.type].layout;
      if (box.width < minW || box.height < minH) c.add("box_too_small", `${path}.box`, `Box is below ${minW} x ${minH} px.`);
      const targets = checkComponent(c, `${path}.component`, element);
      if (element.illustrative_label !== null
        && textWidth(element.illustrative_label, M.label_font_px) + M.label_padding_px > box.width) {
        c.add("text_does_not_fit", `${path}.illustrative_label`, "Illustrative label is wider than the box.");
      }
      checkAnimations(c, path, scene.scene_id, element, targets);
    });
  });
  if (outline) checkOutline(c, composition, outline);
  return c.issues;
}

const report = (composition: VisualComposition | null, issues: Issue[]): ValidationReport =>
  ({ composition, issues, ok: issues.length === 0, codes: [...new Set(issues.map((i) => i.code))].sort() });

/** Structural parse (generated Zod schema) with the same unknown-component pre-check as Python. */
export function parseComposition(input: unknown): { composition: VisualComposition | null; issues: Issue[] } {
  const data = typeof input === "string" ? JSON.parse(input) as unknown : input;
  const unknown: Issue[] = [];
  const scenes = (data as { scenes?: unknown })?.scenes;
  if (Array.isArray(scenes)) {
    scenes.forEach((scene, si) => {
      const elements = (scene as { elements?: unknown })?.elements;
      if (!Array.isArray(elements)) return;
      elements.forEach((element, ei) => {
        const component = (element as { component?: unknown })?.component;
        if (component && typeof component === "object" && !Array.isArray(component)
          && !((component as { type?: unknown }).type as string in COMPONENTS)) {
          unknown.push({ code: "unknown_component", path: `scenes.${si}.elements.${ei}.component.type`,
            message: `Unknown component type ${JSON.stringify((component as { type?: unknown }).type)}.` });
        }
      });
    });
  }
  if (unknown.length) return { composition: null, issues: unknown };
  const parsed = VisualComposition.safeParse(data);
  if (parsed.success) return { composition: parsed.data, issues: [] };
  return { composition: null, issues: parsed.error.issues.map((issue) => ({
    code: "schema", path: issue.path.join(".") || "composition", message: issue.message })) };
}

export function validateComposition(input: unknown, outline: unknown = null): ValidationReport {
  const board = outline === null ? null : StoryboardOutline.parse(outline);
  const { composition, issues } = parseComposition(input);
  if (!composition) return report(null, issues);
  return report(composition, checkRules(composition, board));
}
