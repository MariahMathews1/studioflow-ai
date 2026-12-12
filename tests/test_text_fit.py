"""Text overflow fixtures, safe adjustment, diagnostics and finite recovery."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.visual_composition import main
from scripts.visual_scenes import mock_content
from studioflow_ai.providers import (BudgetLimits, GenerationResponse, InvalidResponseError, MockAIProvider,
                                    OpenAIProvider, OpenAISettings, ProviderTimeoutError, SpendingLedger, TokenUsage)
from studioflow_ai.visual.agent import EXAMPLES, VisualCompositionInputError
from studioflow_ai.visual.catalog import COMPONENTS, TEXT_STYLES, catalog_document
from studioflow_ai.visual.contracts import SceneComposition, StoryboardOutline
from studioflow_ai.visual.demo import demo_inputs
from studioflow_ai.visual.scene_agent import SceneCompositionAgent, SceneOperation, SceneRequest, build_scene_request
from studioflow_ai.visual.scene_store import SceneStore
from studioflow_ai.visual.scene_workflow import run_scenes, scene_limits
from studioflow_ai.visual.text_fit import fit_composition, text_diagnostics
from studioflow_ai.visual.validation import validate_composition


def fixture_case(kind="animated_text"):
    data = json.loads((EXAMPLES / "lidar-synthetic.composition.json").read_text())
    element = deepcopy(COMPONENTS[kind].example)
    if kind == "animated_text":
        element["component"].update(text="Round-trip travel time", emphasis_word=0)
        element["box"] = dict(x=200, y=400, width=400, height=90)
    elif kind == "technical_diagram":
        element["component"]["parts"][0].update(label="Sensor")
        element["component"]["parts"][0]["rect"]["width"] = 0.1
    elif kind == "flow_diagram":
        element["component"].update(direction="horizontal", stages=[
            {"stage_id": "model", "label": "Send pulse"}, {"stage_id": "firmware", "label": "Measure return"}])
        element["box"] = dict(x=72, y=400, width=936, height=600)
    elif kind == "code_snippet":
        element["box"].update(width=400, height=180)
    data["scenes"] = [{"scene_id": "scene-01", "elements": [element]}]
    outline = StoryboardOutline(identity=data["identity"], scenes=[{
        "scene_id": "scene-01", "beats": [{"beat_id": "scene-01-beat-01", "component": kind,
                                             "is_illustrative_example": False, "duration_frames": 120}]}])
    return data, outline


def cross_language_cases():
    results = []
    for kind in ("animated_text", "technical_diagram", "flow_diagram", "code_snippet"):
        data, outline = fixture_case(kind)
        report, changes = fit_composition(data, outline)
        assert report.ok, (kind, report.codes)
        results.append({"original": data, "composition": report.composition.model_dump(mode="json"),
                        "outline": outline.model_dump(mode="json"), "adjustments": [c.model_dump(mode="json") for c in changes]})
    return results


class TextFitTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name)
        self.addCleanup(patch.stopall)
        patch("socket.create_connection", side_effect=AssertionError("Network forbidden")).start()
        patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")).start()
        patch("studioflow_ai.providers.openai.sdk.OpenAI", side_effect=AssertionError("Real client forbidden")).start()

    def test_diagnostics_identify_element_property_style_and_capacity_without_text(self):
        for kind in ("animated_text", "technical_diagram", "flow_diagram", "code_snippet"):
            data, outline = fixture_case(kind)
            diagnostics = text_diagnostics(validate_composition(data, outline))
            self.assertTrue(diagnostics, kind)
            record = diagnostics[0]
            self.assertEqual(record.scene_id, "scene-01")
            self.assertEqual(record.element_index, 0)
            self.assertEqual(record.component_type, kind)
            self.assertEqual(record.rule_code, "text_does_not_fit")
            self.assertGreater(record.text_length, 0)
            self.assertGreater(record.font_px, 0)
            self.assertNotIn("Round-trip travel time", record.model_dump_json())
            self.assertGreater(record.required_width, 0)

    def test_all_adjustment_types_pass_unchanged_validator_and_preserve_wording(self):
        for case in cross_language_cases():
            original = SceneComposition.model_validate(case["original"]["scenes"][0])
            corrected = SceneComposition.model_validate(case["composition"]["scenes"][0])
            comp = original.elements[0].component
            after = corrected.elements[0].component
            if comp.type == "animated_text":
                self.assertEqual(comp.text, after.text)
                self.assertGreaterEqual(TEXT_STYLES[after.text_style], 56)
            elif comp.type == "technical_diagram":
                self.assertEqual([p.label for p in comp.parts], [p.label for p in after.parts])
            elif comp.type == "flow_diagram":
                self.assertEqual(comp.stages, after.stages)
            else:
                self.assertEqual(comp.lines, after.lines)
                self.assertEqual(comp.caption, after.caption)
                self.assertEqual(after.font_px, 44)
            self.assertEqual(original.elements[0].animations, corrected.elements[0].animations)
            self.assertTrue(case["adjustments"])
            self.assertTrue(validate_composition(case["composition"], case["outline"]).ok)

    def test_adjustment_is_idempotent(self):
        data, outline = fixture_case()
        once, _ = fit_composition(data, outline)
        again, changes = fit_composition(once.composition.model_dump(mode="json"), outline)
        self.assertEqual(again.composition, once.composition)
        self.assertEqual(changes, ())

    def test_unbreakable_text_remains_clear_failure_without_changing_words(self):
        data, outline = fixture_case()
        data["scenes"][0]["elements"][0]["component"]["text"] = "X" * 42
        report, changes = fit_composition(data, outline)
        self.assertEqual(report.codes, ["text_does_not_fit"])
        self.assertEqual(changes, ())
        self.assertEqual(report.composition.scenes[0].elements[0].component.text, "X" * 42)

    def test_caption_intrusion_is_never_repaired_or_ignored(self):
        data, outline = fixture_case()
        data["scenes"][0]["elements"][0]["box"]["y"] = 1320
        report, changes = fit_composition(data, outline)
        self.assertIn("caption_safe_area_violation", report.codes)
        self.assertEqual(changes, ())

    def test_no_expansion_into_unrelated_artwork(self):
        data, outline = fixture_case()
        moving = deepcopy(COMPONENTS["moving_object"].example)
        moving["component"] = {"type": "moving_object", "path": [{"x": 0.5, "y": 0.5}]}
        moving["animations"] = [{"operation": "enter", "beat_id": "scene-01-beat-01", "start": 0.0, "end": 1.0}]
        top, bottom = deepcopy(moving), deepcopy(moving)
        top.update(element_id="top", layer=20, box=dict(x=72, y=220, width=936, height=180))
        bottom.update(element_id="bottom", layer=21, box=dict(x=72, y=490, width=936, height=790))
        data["scenes"][0]["elements"] += [top, bottom]
        report, changes = fit_composition(data, outline)
        self.assertEqual(report.codes, ["text_does_not_fit"])
        self.assertEqual(changes, ())

    def test_diagram_node_is_not_grown_over_another_part(self):
        data, outline = fixture_case("technical_diagram")
        data["scenes"][0]["elements"][0]["component"]["parts"][1]["rect"]["x"] = 0.19
        report, changes = fit_composition(data, outline)
        self.assertIn("text_does_not_fit", report.codes)
        self.assertEqual(changes, ())

    def test_labels_with_fixed_fonts_are_not_shrunk_or_rewritten(self):
        data, outline = fixture_case("technical_diagram")
        comp = data["scenes"][0]["elements"][0]["component"]
        comp["parts"][0]["label"] = "X" * 24
        # A fully occupied panel leaves no safe room to enlarge the labeled node.
        comp["parts"][1]["rect"]["x"] = 0.19
        report, changes = fit_composition(data, outline)
        self.assertIn("text_does_not_fit", report.codes)
        self.assertEqual(changes, ())

    def test_catalog_guidance_and_examples_match_real_constraints(self):
        guidance = catalog_document()["text_fitting"]
        self.assertIn("104px", " ".join(guidance["rules"]))
        self.assertIn("22 characters", " ".join(guidance["rules"]))
        for example in guidance["validated_examples"]:
            data, outline = fixture_case(example["type"])
            e = data["scenes"][0]["elements"][0]
            if example["type"] == "animated_text":
                e["component"].update(text=example["text"], text_style=example["text_style"])
                e["box"] = example["box"]
            elif example["type"] == "technical_diagram":
                e["component"]["parts"][0].update(label=example["label"], rect=example["part_rect"])
            else:
                e["component"]["direction"] = example["direction"]
                e["component"]["stages"] = [{"stage_id": f"stage{i}", "label": label} for i, label in enumerate(example["labels"])]
                e["animations"] = [e["animations"][0]]
                e["box"] = example["box"]
            self.assertTrue(validate_composition(data, outline).ok, example)


class TextRecoveryTests(unittest.TestCase):
    def setUp(self):
        TextFitTests.setUp(self)
        self.request, _ = demo_inputs(scene_count=6)
        self.operation = SceneOperation(request=self.request)
        self.store = SceneStore.create(self.data, self.operation)

    def content(self, sid, *, overflow=False, repairable=False):
        content = json.loads(mock_content(self.operation, sid))
        if overflow or repairable:
            content["elements"].append({"element_id": "headline", "layer": 40,
                "box": {"x": 72, "y": 220, "width": 936, "height": 90},
                "component": {"type": "animated_text", "text": "X" * 42 if overflow else "Round-trip travel time"},
                "animations": [{"operation": "enter", "beat_id": f"{sid}-beat-01", "start": 0.0, "end": 1.0}]})
        return json.dumps(content)

    def exhaust(self):
        provider = MockAIProvider([self.content("scene-01"), self.content("scene-02", overflow=True)])
        run_scenes(self.store, lambda *_: provider)
        run_scenes(self.store, lambda *_: MockAIProvider([self.content("scene-02", overflow=True)]), scene_id="scene-02", regenerate=True)

    def test_new_failures_keep_diagnostics_usage_and_private_typed_candidates(self):
        self.exhaust()
        path, _, _, failure = self.store.attempts()[-1]
        self.assertEqual(failure.validation_rule_codes, ("text_does_not_fit",))
        self.assertTrue(failure.diagnostics)
        self.assertEqual(failure.diagnostics[0].scene_id, "scene-02")
        self.assertNotIn("X" * 42, failure.model_dump_json())
        candidate = json.loads((path / "candidate.json").read_text())
        self.assertNotIn("content", candidate["response_metadata"])
        self.assertEqual((path / "candidate.json").stat().st_mode & 0o777, 0o600)

    def test_explicit_recovery_preserves_prior_artifacts_and_includes_corrective_context(self):
        self.exhaust()
        before = {p: p.read_bytes() for p in self.store.directory.rglob("*.json")}
        self.assertTrue(self.store.recovery_plan("scene-02")["eligible"])
        provider = MockAIProvider([self.content("scene-02", repairable=True)])
        output = run_scenes(self.store, lambda *_: provider, scene_id="scene-02", recover_text_fit=True)
        self.assertEqual(output["scenes"][1]["status"], "completed")
        self.assertEqual(output["maximum_attempted_calls"], 8)
        self.assertEqual(len(self.store.attempts()), 4)
        self.assertTrue(self.store.selected()[1].layout_adjustments)
        self.assertEqual(self.store.selected()[1].scene.elements[-1].component.text, "Round-trip travel time")
        for path, contents in before.items():
            self.assertEqual(path.read_bytes(), contents)
        feedback = json.loads(provider.requests[0].user_prompt)["previous_validation_feedback"]
        self.assertEqual(feedback["rule_codes"], ["text_does_not_fit"])
        self.assertTrue(feedback["diagnostics"])
        self.assertNotIn("X" * 42, json.dumps(feedback))
        with self.assertRaises(VisualCompositionInputError):
            run_scenes(self.store, lambda *_: self.fail("No fourth attempt"), scene_id="scene-02", recover_text_fit=True)

    def test_recovery_cannot_override_other_failure_classes_or_ordinary_limits(self):
        self.exhaust()
        with self.assertRaises(VisualCompositionInputError):
            run_scenes(self.store, lambda *_: self.fail("No implicit extra attempt"), scene_id="scene-02", regenerate=True)
        with self.assertRaises(VisualCompositionInputError):
            run_scenes(self.store, lambda *_: self.fail("No recovery of pending scene"), scene_id="scene-03", recover_text_fit=True)
        self.assertEqual(BudgetLimits().max_calls_per_workflow, 3)
        self.assertEqual(scene_limits(self.operation, 1, 1).max_calls_per_workflow, 8)
        self.assertEqual(str(scene_limits(self.operation, 1, 1).workflow_usd), "0.50")
        with self.assertRaises(VisualCompositionInputError):
            scene_limits(self.operation, 1, 2)

    def test_failed_recovery_is_terminal_and_cannot_authorize_unlimited_attempts(self):
        self.exhaust()
        result = run_scenes(self.store, lambda *_: MockAIProvider([self.content("scene-02", overflow=True)]),
                            scene_id="scene-02", recover_text_fit=True)
        self.assertEqual(result["status"], "failed")
        self.assertFalse(self.store.recovery_plan("scene-02")["eligible"])
        self.assertEqual(len(self.store.selected()), 1)
        with self.assertRaises(VisualCompositionInputError):
            self.store.start("scene-02", regenerate=True, recover_text_fit=True)

    def test_legacy_codes_without_diagnostics_remain_usable_correction_context(self):
        self.exhaust()
        for path, _, _, failure in self.store.attempts():
            if failure:
                data = json.loads((path / "scene-failure.json").read_text())
                data.pop("diagnostics")
                (path / "scene-failure.json").write_text(json.dumps(data))
                (path / "candidate.json").unlink()  # reproduce the legacy missing-output condition
        self.assertFalse(self.store.recovery_plan("scene-02")["candidate_available"])
        files = {p: p.read_bytes() for p in self.store.directory.rglob("*") if p.is_file()}
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(main(["scene-generate", "--execution-dir", str(self.store.directory), "--scene-id", "scene-02", "--recover-text-fit"]), 0)
        plan = json.loads(out.getvalue())
        self.assertTrue(plan["text_fit_recovery"]["eligible"])
        self.assertEqual(plan["text_fit_recovery"]["previous_diagnostics"], [])
        self.assertEqual({p: p.read_bytes() for p in files}, files)
        self.assertFalse((self.store.directory / "text-fit-recovery-grant.json").exists())

    def test_recovery_refuses_provider_failures_and_only_one_scene_grant(self):
        self.exhaust()
        run_scenes(self.store, lambda *_: MockAIProvider([self.content("scene-02")]), scene_id="scene-02", recover_text_fit=True)
        run_scenes(self.store, lambda *_: MockAIProvider([ProviderTimeoutError()]), scene_id="scene-03")
        run_scenes(self.store, lambda *_: MockAIProvider([ProviderTimeoutError()]), scene_id="scene-03", regenerate=True)
        self.assertFalse(self.store.recovery_plan("scene-03")["eligible"])
        # Even a second scene with exactly two qualifying text failures cannot
        # receive another exception after this operation used Scene 02's grant.
        run_scenes(self.store, lambda *_: MockAIProvider([self.content("scene-04", overflow=True)]), scene_id="scene-04")
        run_scenes(self.store, lambda *_: MockAIProvider([self.content("scene-04", overflow=True)]), scene_id="scene-04", regenerate=True)
        self.assertFalse(self.store.recovery_plan("scene-04")["eligible"])
        with self.assertRaises(VisualCompositionInputError):
            self.store.start("scene-04", regenerate=True, recover_text_fit=True)

    def test_original_composition_agent_uses_the_same_safe_layout_pass(self):
        from studioflow_ai.visual.agent import VisualCompositionAgent
        request, _ = demo_inputs()
        content = json.loads(self.content("scene-01", repairable=True))
        draft = {"title": "SYNTHETIC TEST DATA", "scenes": [{"scene_id": "scene-01", "elements": content["elements"]}]}
        result = VisualCompositionAgent(MockAIProvider([json.dumps(draft)])).run(request)
        self.assertTrue(result.layout_adjustments)
        self.assertEqual(result.composition.scenes[0].elements[-1].component.text, "Round-trip travel time")

    def live_fixture(self):
        # All response data is synthetic test content; only this fake SDK transport
        # marks responses actual to exercise the real ledger path, never network.
        responses = [self.content("scene-01"), self.content("scene-02", overflow=True),
                     self.content("scene-02", overflow=True), self.content("scene-02", repairable=True),
                     *[self.content(f"scene-{i:02d}") for i in range(3, 7)]]
        from tests.test_visual_agent import VisualAgentTests
        request = VisualAgentTests.real_labeled_request(self)
        operation = SceneOperation(request=request, mode="live", spending_ledger_path=str(self.data / "spending.sqlite3"))
        store = SceneStore.create(self.data, operation)
        calls = []
        test = self
        class Client:
            def with_options(inner, **options):
                test.assertEqual(options["max_retries"], 0)
                inner.responses = inner
                return inner
            def create(inner, **params):
                calls.append(params)
                return SimpleNamespace(model=params["model"], id=f"offline-{len(calls)}", status="completed", output=[],
                                       output_text=responses[len(calls)-1], usage=SimpleNamespace(input_tokens=100, output_tokens=50))
        def factory(op, limits):
            return OpenAIProvider(budget_workflow_id=op.execution_id, ledger=SpendingLedger(Path(op.spending_ledger_path), limits=limits),
                                  settings=OpenAISettings(max_output_tokens=op.max_output_tokens), client=Client(), allow_live=True)
        run_scenes(store, factory)
        run_scenes(store, factory, scene_id="scene-02", regenerate=True)
        return operation, store, calls, factory

    def test_live_recovery_and_continuation_share_all_original_costs_and_eight_call_ceiling(self):
        operation, store, calls, factory = self.live_fixture()
        before = SpendingLedger(Path(operation.spending_ledger_path)).records()
        self.assertEqual(len(before), 3)
        run_scenes(store, factory, scene_id="scene-02", recover_text_fit=True)
        output = run_scenes(SceneStore(store.directory), factory)
        self.assertEqual(output["status"], "awaiting_human_review")
        after = SpendingLedger(Path(operation.spending_ledger_path)).records()
        self.assertEqual(after[:3], before)
        self.assertEqual(len(after), 8)
        self.assertEqual(len(calls), 8)
        self.assertEqual({row.workflow_id for row in after}, {operation.execution_id})
        self.assertEqual(output["maximum_attempted_calls"], 8)

    def test_recovery_never_resets_dollars_or_uncertain_reservations(self):
        from studioflow_ai.providers.budget import TERRA_PRICING
        operation, store, calls, factory = self.live_fixture()
        ledger = SpendingLedger(Path(operation.spending_ledger_path), limits=scene_limits(operation, 1))
        # An unresolved prior reservation encumbers the same operation budget.
        ledger.reserve(operation.execution_id, TERRA_PRICING, input_tokens=460000, max_output_tokens=1)
        before = ledger.records()
        outcome = run_scenes(store, factory, scene_id="scene-02", recover_text_fit=True)
        self.assertEqual(outcome["scenes"][1]["attempts"][-1]["failure"]["error"], "BudgetExceededError")
        self.assertEqual(ledger.records(), before)
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(store.selected()), 1)


if __name__ == "__main__":
    unittest.main()
