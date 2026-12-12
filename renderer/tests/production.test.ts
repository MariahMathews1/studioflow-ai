import { existsSync, readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { CATALOG } from "../src/composition/catalog";
import { CompositionRenderError } from "../src/composition/prepare";
import { activeWordIndex, captionAtFrame } from "../src/data/timeline";
import { parseProductionManifest, PRODUCTION_SCHEMA, ProductionManifestError } from "../src/production/manifest";
import { fixtureManifest } from "./fixture";

/* Phase 5.5B: the generic production manifest (prepared by scripts.prepare_production). */
const clone = <T,>(value: T): T => JSON.parse(JSON.stringify(value)) as T;
const PREFIX = "prepared/productions/00000000-0000-4000-8000-000000000001/00000000-0000-4000-8000-000000000099";
const PATH = `${PREFIX}/production-manifest.json`;

/** The fixture render manifest plus one catalog example per storyboard beat. */
function fixtureProduction(): any {
  const base = fixtureManifest();
  const identity = { storyboard_id: base.identity.storyboard_id, script_id: base.identity.script_id,
    script_sha256: base.identity.script_sha256, narration_fingerprint: base.identity.narration_fingerprint,
    narration_sha256: base.identity.narration_sha256 };
  const outline = { identity, scenes: base.scenes.map((scene) => ({ scene_id: scene.scene_id, claim_ids: [],
    beats: scene.beats.map((beat) => ({ beat_id: beat.beat_id, component: beat.component,
      is_illustrative_example: beat.is_illustrative_example, claim_ids: [], duration_frames: beat.end_frame - beat.start_frame })) })) };
  const scenes = base.scenes.map((scene) => ({ scene_id: scene.scene_id, elements: scene.beats.map((beat, k) => {
    const element = clone((CATALOG.components as any)[beat.component].example);
    element.element_id = `e_${scene.scene_id.slice(-2)}_${k + 1}`;
    element.layer = k + 1;
    for (const step of element.animations) step.beat_id = beat.beat_id;
    return element;
  }) }));
  const composition = { composition_schema: "studioflow.visual-composition.v1", catalog_version: "1.0",
    composition_id: "vc-production-fixture", title: "Production fixture", identity, is_synthetic_test_data: false,
    notice: "Unreviewed visual draft.", scenes };
  return { ...base, schema: PRODUCTION_SCHEMA, audio: { ...base.audio, file: `${PREFIX}/narration.wav` },
    provenance: { ...base.provenance, composition_is_synthetic: false },
    production: { production_id: "00000000-0000-4000-8000-000000000099", kind: "scene_assembly", static_prefix: PREFIX,
      visual_execution_id: "00000000-0000-4000-8000-000000000098", visual_result_sha256: "b".repeat(64),
      composition_sha256: "c".repeat(64), outline_sha256: "d".repeat(64), selected_attempt_ids: null,
      approval_id: "00000000-0000-4000-8000-000000000097", creative_warning_count: 0,
      visual_fact_check_status: "not_fact_checked", human_review_status: "pending", review_preview_only: true },
    visual: { composition, outline } };
}

describe("production manifest", () => {
  it("accepts a versioned review revision whose publication stays unauthorised (Phase 5.5C)", () => {
    const m = fixtureProduction();
    const revision = { revision_id: "00000000-0000-4000-8000-000000000099", sequence: 1,
      revision_chain: ["00000000-0000-4000-8000-000000000099"], base_kind: "scene_assembly",
      base_result_sha256: "e".repeat(64), assembly_result_sha256: "e".repeat(64), edited_scene_ids: ["scene-02"],
      human_visual_review: "approved", publication_status: "not_authorized" };
    m.production = { ...m.production, kind: "review_revision", review_revision: revision };
    expect(parseProductionManifest(m, PATH).manifest.production.review_revision?.human_visual_review).toBe("approved");
    for (const bad of [{ publication_status: "authorized" }, { revision_chain: [] }, { edited_scene_ids: [] },
      { human_visual_review: "published" }]) {
      const copy = clone(m);
      copy.production.review_revision = { ...revision, ...bad };
      expect(() => parseProductionManifest(copy, PATH), JSON.stringify(bad)).toThrow(ProductionManifestError);
    }
  });

  it("accepts a consistent production and derives the storyboard timeline exactly", () => {
    const { manifest, prepared } = parseProductionManifest(fixtureProduction(), PATH);
    expect(prepared.timeline.totalFrames).toBe(manifest.video.duration_in_frames);
    expect(prepared.timeline.scenes.map((s) => [s.start, s.end])).toEqual(manifest.scenes.map((s) => [s.start_frame, s.end_frame]));
  });

  it("rejects artifact identity mismatches", () => {
    for (const key of ["narration_fingerprint", "script_id", "storyboard_id"] as const) {
      const m = fixtureProduction();
      m.visual.composition.identity[key] = key === "narration_fingerprint" ? "ffffffffffffffff" : "00000000-0000-4000-8000-0000000000ff";
      m.visual.outline.identity[key] = m.visual.composition.identity[key];
      expect(() => parseProductionManifest(m, PATH), key).toThrow(ProductionManifestError);
    }
  });

  it("isolates assets per production and never uses the pilot folder", () => {
    const pilotAudio = fixtureProduction();
    pilotAudio.audio.file = "prepared/current/narration.wav";
    expect(() => parseProductionManifest(pilotAudio, PATH)).toThrow(/own prepared copy/);
    const pilotPrefix = fixtureProduction();
    pilotPrefix.production.static_prefix = "prepared/current";
    expect(() => parseProductionManifest(pilotPrefix)).toThrow(ProductionManifestError);
    expect(() => parseProductionManifest(fixtureProduction(),
      "prepared/productions/00000000-0000-4000-8000-000000000001/other/production-manifest.json")).toThrow(/different production/);
    const otherProject = fixtureProduction();
    otherProject.identity.project_id = "00000000-0000-4000-8000-000000000077";
    expect(() => parseProductionManifest(otherProject, PATH)).toThrow(/its project/);
  });

  it("rejects any second timing authority", () => {
    const shifted = fixtureProduction();
    shifted.visual.outline.scenes[1].beats[0].duration_frames = 11;
    shifted.visual.outline.scenes[1].beats[1].duration_frames = 11;
    expect(() => parseProductionManifest(shifted, PATH)).toThrow(/beat timing differs/);
    const longer = fixtureProduction();
    longer.visual.outline.scenes[1].beats[1].duration_frames = 30;
    expect(() => parseProductionManifest(longer, PATH)).toThrow(/narration timeline/);
  });

  it("refuses invalid compositions and synthetic-label mismatches", () => {
    const invalid = fixtureProduction();
    invalid.visual.composition.scenes[0].elements[0].component.type = "hologram";
    expect(() => parseProductionManifest(invalid, PATH)).toThrow(CompositionRenderError);
    const missingBeat = fixtureProduction();
    missingBeat.visual.composition.scenes[1].elements.pop();
    expect(() => parseProductionManifest(missingBeat, PATH)).toThrow(CompositionRenderError);
    const relabeled = fixtureProduction();
    relabeled.provenance.composition_is_synthetic = true;
    expect(() => parseProductionManifest(relabeled, PATH)).toThrow(/synthetic labeling/);
  });

  it("keeps captions synchronized with the narration frames", () => {
    const { manifest } = parseProductionManifest(fixtureProduction(), PATH);
    expect(captionAtFrame(manifest.captions.items, 0)?.caption_id).toBe("cap-001");
    expect(activeWordIndex(manifest.captions.items[0]!, 30, 30)).toBe(3); // 1.0 s -> "3D"
    expect(activeWordIndex(manifest.captions.items[0]!, 33, 30)).toBe(4); // 1.1 s -> "printer"
    const late = fixtureProduction();
    late.captions.items[1].end_frame = 121;
    expect(() => parseProductionManifest(late, PATH)).toThrow(/beyond final frame/);
  });
});

/* Local real-production check: runs only where the owner prepared assets (ignored data). */
const productions = fileURLToPath(new URL("../public/prepared/productions", import.meta.url));
const prepared = existsSync(productions) ? readdirSync(productions, { recursive: true, encoding: "utf-8" })
  .filter((p) => p.endsWith("production-manifest.json")) : [];
describe.skipIf(prepared.length === 0)("locally prepared productions", () => {
  for (const relative of prepared) {
    it(`${relative} validates frame-exactly with real captions`, () => {
      const path = `prepared/productions/${relative.split("\\").join("/")}`;
      const { manifest, prepared: p } = parseProductionManifest(JSON.parse(readFileSync(`${productions}/${relative}`, "utf-8")), path);
      expect(p.timeline.totalFrames).toBe(manifest.video.duration_in_frames);
      expect(manifest.captions.items.at(-1)!.end_frame).toBeLessThanOrEqual(manifest.video.duration_in_frames);
      expect(manifest.video.duration_in_frames).toBeGreaterThanOrEqual(Math.ceil(manifest.video.narration_duration_seconds * 30 - 1e-6));
    });
  }
});
