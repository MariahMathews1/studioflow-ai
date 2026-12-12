"""Phase 5.1 visual composition contracts: catalog, schema, validation, examples, parity."""

from contextlib import redirect_stdout
import copy
from io import StringIO
import json
from pathlib import Path
from typing import get_args
import unittest

from scripts.export_visual_contracts import artifacts, main as export_main
from studioflow_ai.storyboard.contracts import ComponentType
from studioflow_ai.visual import (
    COMPONENTS, PROPS_MODELS, RULE_CODES, StoryboardOutline, VisualComposition, catalog_document,
    outline_from_storyboard, parse_composition, validate_composition,
)
from studioflow_ai.visual.contracts import AnimationOperation
from studioflow_ai.visual.validation import headline_lines
from tests.test_storyboard import StoryboardTestCase


CONTRACTS = Path(__file__).resolve().parents[1] / "contracts" / "visual"
EXAMPLES = sorted(p.name.removesuffix(".composition.json") for p in (CONTRACTS / "examples").glob("*.composition.json"))


def load(path: str):
    return json.loads((CONTRACTS / path).read_text(encoding="utf-8"))


def patch(doc, sets=(), deletes=()):
    for path, value in sets:
        target = doc
        for key in path[:-1]:
            target = target[key]
        if isinstance(target, list) and path[-1] == len(target):
            target.append(value)
        else:
            target[path[-1]] = value
    for path in deletes:
        target = doc
        for key in path[:-1]:
            target = target[key]
        del target[path[-1]]
    return doc


class GeneratedArtifactTests(unittest.TestCase):
    def test_committed_schema_catalog_and_zod_are_up_to_date(self):
        stale = [path.name for path, content in artifacts().items() if path.read_text(encoding="utf-8") != content]
        self.assertEqual(stale, [], "run: python -m scripts.export_visual_contracts")
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(export_main(["--check"]), 0)
        self.assertIn("up to date", out.getvalue())

    def test_generated_zod_is_marked_and_covers_every_model(self):
        zod = (Path(__file__).resolve().parents[1] / "renderer/src/composition/schema.generated.ts").read_text()
        self.assertTrue(zod.startswith("// GENERATED"))
        for name in ("VisualComposition", "StoryboardOutline", "AnimationStep", *[m.__name__ for m in PROPS_MODELS.values()]):
            self.assertIn(f"export const {name} = ", zod)


class CatalogTests(unittest.TestCase):
    def test_catalog_covers_exactly_the_storyboard_vocabulary(self):
        document = catalog_document()
        self.assertEqual(list(document["components"]), list(get_args(ComponentType)))
        self.assertEqual(set(PROPS_MODELS), set(get_args(ComponentType)))
        self.assertEqual(document["canvas"]["width"], 1080)
        self.assertEqual(document["canvas"]["caption_reserved_area"], {"x": 72, "y": 1320, "width": 936, "height": 260})

    def test_entries_describe_properties_operations_layout_example_and_limits(self):
        operations = set(get_args(AnimationOperation))
        for name, entry in catalog_document()["components"].items():
            with self.subTest(component=name):
                fields = set(PROPS_MODELS[name].model_fields) - {"type"}
                self.assertEqual(set(entry["properties"]), fields)
                self.assertTrue(set(entry["operations"]) <= operations)
                self.assertTrue(set(entry["entrance_operations"]) <= set(entry["operations"]))
                self.assertIn("exit", entry["operations"])
                self.assertEqual(entry["generic_rendering"], "implemented")
                self.assertTrue(entry["renderer_primitives"] and entry["limitations"])
                self.assertGreater(entry["layout"]["min_width_px"], 0)
                required = {k for k, v in entry["properties"].items() if v["required"]}
                self.assertTrue(required <= set(entry["example"]["component"]))

    def test_catalog_examples_are_valid_elements(self):
        base = load("examples/animated-text.composition.json")
        for name, entry in COMPONENTS.items():
            with self.subTest(component=name):
                composition = copy.deepcopy(base)
                composition["scenes"][0]["elements"] = [entry.example]
                self.assertEqual(validate_composition(composition).issues, ())


class ExampleTests(unittest.TestCase):
    def test_seven_synthetic_demonstrations(self):
        self.assertEqual(EXAMPLES, ["animated-text", "flow-diagram", "layers-and-code", "lidar-synthetic", "speed-graph", "square-path",
                                    "technical-illustration"])

    def test_examples_validate_against_their_outlines_and_round_trip(self):
        for name in EXAMPLES:
            with self.subTest(example=name):
                report = validate_composition(load(f"examples/{name}.composition.json"),
                                              load(f"examples/{name}.outline.json"))
                self.assertEqual(report.issues, ())
                composition = report.composition
                self.assertTrue(composition.is_synthetic_test_data)
                self.assertIn("SYNTHETIC TEST DATA", composition.notice)
                again = validate_composition(composition.model_dump_json())
                self.assertTrue(again.ok)
                self.assertEqual(again.composition, composition)
                self.assertEqual(VisualComposition.model_validate_json(composition.model_dump_json()), composition)

    def test_lidar_example_is_labeled_illustrative_test_data(self):
        composition = validate_composition(load("examples/lidar-synthetic.composition.json")).composition
        types = {e.component.type for e in composition.scenes[0].elements}
        self.assertTrue({"coordinate_grid", "technical_diagram", "path_tracing"} <= types)
        ray = next(e for e in composition.scenes[0].elements if e.element_id == "ray")
        self.assertEqual(ray.illustrative_label, "Illustrative ray")


class InvalidCaseTests(unittest.TestCase):
    """The same corpus runs in renderer/tests/composition.test.ts; both must report these codes."""

    cases = load("fixtures/invalid-cases.json")["cases"]

    def test_each_case_reports_exactly_its_rule_codes(self):
        for case in self.cases:
            with self.subTest(case=case["name"]):
                composition = patch(load(f"examples/{case['example']}.composition.json"), case.get("set", ()),
                                    case.get("delete", ()))
                outline = patch(load(f"examples/{case['example']}.outline.json"), case.get("outline_set", ()))
                report = validate_composition(composition, outline if case["with_outline"] else None)
                self.assertEqual(report.codes, case["expect"])
                self.assertFalse(report.ok)

    def test_corpus_exercises_every_rule_code(self):
        used = {code for case in self.cases for code in case["expect"]}
        self.assertEqual(used, set(RULE_CODES))

    def test_non_finite_numbers_and_json_text(self):
        composition = load("examples/square-path.composition.json")
        composition["scenes"][0]["elements"][1]["component"]["points"][0]["x"] = float("inf")
        self.assertEqual([i.code for i in parse_composition(composition)[1]], ["schema"])
        self.assertEqual([i.code for i in parse_composition('{"scenes": [], "x": NaN}')[1]], ["schema"])
        text = (CONTRACTS / "examples/square-path.composition.json").read_text()
        self.assertTrue(validate_composition(text).ok)

    def test_headline_estimate(self):
        self.assertEqual(headline_lines("From file to motion", 104, 936), 2)
        self.assertIsNone(headline_lines("Supercalifragilistic", 104, 300))


class StoryboardCompatibilityTests(StoryboardTestCase):
    def composition_for(self, outline: StoryboardOutline) -> dict:
        """One catalog-example element per storyboard beat, retargeted to that beat."""
        scenes = []
        for scene in outline.scenes:
            elements = []
            for number, beat in enumerate(scene.beats, start=1):
                element = copy.deepcopy(COMPONENTS[beat.component].example)
                element.update(element_id=f"e_{scene.scene_id[-2:]}_{number}", layer=number)
                for step in element["animations"]:
                    step["beat_id"] = beat.beat_id
                if beat.is_illustrative_example:
                    element["illustrative_label"] = "Example"
                elements.append(element)
            scenes.append({"scene_id": scene.scene_id, "elements": elements})
        return {"composition_schema": "studioflow.visual-composition.v1", "catalog_version": "1.0",
                "composition_id": "storyboard-compatibility", "title": "Compatibility check",
                "identity": outline.identity.model_dump(mode="json"), "is_synthetic_test_data": True,
                "notice": "SYNTHETIC TEST DATA", "scenes": scenes}

    def test_outline_from_a_real_storyboard_drives_coverage_and_identity(self):
        storyboard = self.assemble(self.draft())
        outline = outline_from_storyboard(storyboard)
        self.assertEqual([s.scene_id for s in outline.scenes], [s.scene_id for s in storyboard.scenes])
        self.assertEqual(outline.identity.narration_sha256, storyboard.narration_sha256)
        self.assertEqual(outline.scenes[0].beats[0].duration_frames,
                         storyboard.scenes[0].beats[0].end_frame - storyboard.scenes[0].beats[0].start_frame)
        composition = self.composition_for(outline)
        self.assertEqual(validate_composition(composition, outline).issues, ())

        composition["identity"]["narration_fingerprint"] = "0" * 16
        composition["scenes"] = composition["scenes"][:-1] if len(composition["scenes"]) > 1 else composition["scenes"]
        codes = validate_composition(composition, outline).codes
        self.assertIn("identity_mismatch", codes)
        if len(outline.scenes) > 1:
            self.assertIn("scene_coverage", codes)


if __name__ == "__main__":
    unittest.main()
