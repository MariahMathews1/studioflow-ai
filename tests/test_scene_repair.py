"""Phase 5.4.2: explicit, validated, offline repair of a saved failed scene candidate."""

from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
import unittest

from scripts.visual_composition import main
from scripts.visual_scenes import mock_content
from studioflow_ai.providers import MockAIProvider, SpendingLedger
from studioflow_ai.visual.agent import VisualCompositionInputError
from studioflow_ai.visual.contracts import StoryboardOutline
from studioflow_ai.visual.scene_agent import SceneOperation, SceneResult
from studioflow_ai.visual.scene_repair import plan_repair, save_repair
from studioflow_ai.visual.scene_store import SceneStore
from studioflow_ai.visual.scene_workflow import run_scenes
from studioflow_ai.visual.service import CompositionStorageError
from studioflow_ai.visual.text_fit import fit_composition
from studioflow_ai.visual.validation import validate_composition
from tests import test_text_fit


CONTRACTS = Path(__file__).resolve().parents[1] / "contracts" / "visual"


def failing_pattern(operation, sid):
    """The live Scene 05 failure pattern on synthetic content: an uncovered beat, an
    oversized heading and a too-narrow node label under a co-registered overlay."""
    content = json.loads(mock_content(operation, sid))
    elements = [e for e in content["elements"] if e["component"]["type"] != "moving_object"]
    grid = next(e for e in elements if e["component"]["type"] == "coordinate_grid")
    grid["animations"].append({"operation": "exit", "beat_id": f"{sid}-beat-01", "start": 0.9, "end": 1.0})
    sensor = next(e for e in elements if e["component"]["type"] == "technical_diagram")
    sensor["component"]["parts"][0]["rect"].update(x=0.1, width=0.5)
    sensor["animations"].append({"operation": "exit", "beat_id": f"{sid}-beat-02", "start": 0.92, "end": 1.0})
    elements.append({"element_id": "beam", "layer": 30, "box": sensor["box"],
                     "component": {"type": "path_tracing", "points": [{"x": 0.0, "y": 0.5}, {"x": 0.35, "y": 0.5}]},
                     "animations": [{"operation": "trace", "beat_id": f"{sid}-beat-02", "start": 0.5, "end": 0.9}]})
    elements.append({"element_id": "directions", "layer": 31, "box": {"x": 100, "y": 245, "width": 880, "height": 110},
                     "component": {"type": "animated_text", "text": "Different directions", "text_style": "heading"},
                     "animations": [{"operation": "enter", "beat_id": f"{sid}-beat-01", "start": 0.0, "end": 0.3}]})
    return json.dumps({**content, "elements": elements})


def human_edit(operation, sid, path: Path, *, extra=None):
    """The human restores coverage with the storyboard's own component and wording-free marker."""
    content = json.loads(failing_pattern(operation, sid))
    original = json.loads(mock_content(operation, sid))
    content["elements"].append(next(e for e in original["elements"] if e["component"]["type"] == "moving_object"))
    if extra:
        content["elements"].append(extra)
    path.write_text(json.dumps(content))
    return path


def tree(directory: Path) -> dict:
    return {p: p.read_bytes() for p in directory.rglob("*") if p.is_file()}


class SceneRepairTests(unittest.TestCase):
    def setUp(self):
        test_text_fit.TextRecoveryTests.setUp(self)
        provider = MockAIProvider([mock_content(self.operation, "scene-01"), failing_pattern(self.operation, "scene-02")])
        run_scenes(self.store, lambda *_: provider)
        self.attempt = self.store.attempts()[-1]

    def edit(self, **kwargs):
        return human_edit(self.operation, "scene-02", self.data / "edit.json", **kwargs)

    def test_actual_failure_pattern_is_mixed_and_the_generation_pass_does_not_touch_it(self):
        path, start, result, failure = self.attempt
        self.assertIsNone(result)
        self.assertEqual(failure.validation_rule_codes, ("beat_component_missing", "text_does_not_fit"))
        self.assertEqual(failure.layout_adjustments, ())
        self.assertEqual(len(failure.diagnostics), 2)
        self.assertTrue((path / "candidate.json").is_file())

    def test_dry_run_repairs_text_reports_exact_coverage_and_writes_nothing(self):
        before = tree(self.data)
        report, _ = plan_repair(self.store, "scene-02")
        self.assertEqual(tree(self.data), before)
        self.assertEqual((report["provider_calls"], report["network_requests"], report["ledger_opened"]), (0, 0, False))
        self.assertEqual(report["before"]["codes"], ["beat_component_missing", "text_does_not_fit"])
        self.assertEqual(report["after"]["codes"], ["beat_component_missing"])
        self.assertEqual({a["property"] for a in report["layout_adjustments"]}, {"component.text_style", "component.parts"})
        self.assertEqual(report["status"], "requires_human_edit")
        [requirement] = report["requirements"]
        self.assertEqual((requirement["beat_id"], requirement["component"]), ("scene-02-beat-04", "moving_object"))
        self.assertEqual(requirement["duration_frames"], 90)
        self.assertEqual(requirement["element_count"], 5)
        self.assertEqual(report["source_attempt"]["attempt_id"], str(self.attempt[1].attempt_id))
        self.assertEqual(report["accounting"]["offline_repair_provider_calls"], 0)

    def test_generation_policy_is_unchanged_and_repair_policy_never_hides_other_violations(self):
        operation = self.store.operation
        from studioflow_ai.visual.scene_agent import scene_composition
        from studioflow_ai.visual.scene_repair import _namespace
        from studioflow_ai.visual.scene_agent import SceneContent
        from studioflow_ai.visual.validation import outline_from_storyboard
        scene, _, _ = _namespace("scene-02", SceneContent.model_validate_json(failing_pattern(self.operation, "scene-02")))
        data = scene_composition(operation, scene, True)
        outline = outline_from_storyboard(operation.request.storyboard.storyboard)
        outline = outline.model_copy(update={"scenes": tuple(s for s in outline.scenes if s.scene_id == "scene-02")})
        report, changes = fit_composition(data, outline)
        self.assertEqual((report.codes, changes), (["beat_component_missing", "text_does_not_fit"], ()))
        repaired, changes = fit_composition(data, outline, policy="offline-repair-v1")
        self.assertEqual(repaired.codes, ["beat_component_missing"])
        self.assertEqual(len(changes), 2)
        with self.assertRaises(ValueError):
            fit_composition(data, outline, policy="anything")
        # Generation policy still refuses to widen a node under a co-registered overlay.
        data["scenes"][0]["elements"] = [e for e in data["scenes"][0]["elements"] if e["component"]["type"] != "animated_text"
                                         or e["component"]["text"] != "Different directions"]
        moving = json.loads(mock_content(self.operation, "scene-02"))["elements"][-1]
        data["scenes"][0]["elements"].append({**moving, "element_id": "s02_e99"})
        only_text = validate_composition(data, outline)
        self.assertEqual(only_text.codes, ["text_does_not_fit"])
        self.assertEqual(fit_composition(data, outline)[1], ())
        self.assertTrue(fit_composition(data, outline, policy="offline-repair-v1")[0].ok)

    def test_accept_refuses_an_incomplete_repair_without_writing(self):
        before = tree(self.data)
        with redirect_stdout(StringIO()) as out:
            code = main(["scene-repair", "--execution-dir", str(self.store.directory), "--scene-id", "scene-02", "--accept"])
        self.assertEqual(code, 1)
        output = json.loads(out.getvalue())
        self.assertFalse(output["accepted"])
        self.assertEqual(output["requirements"][0]["beat_id"], "scene-02-beat-04")
        self.assertEqual(tree(self.data), before)

    def test_saved_repairs_are_versioned_private_and_keep_originals(self):
        originals = tree(self.attempt[0])
        first = save_repair(self.store, "scene-02")
        second = save_repair(self.store, "scene-02")
        self.assertEqual(tree(self.attempt[0]), originals)
        rows = self.store.repairs()
        self.assertEqual([r.sequence for _, r, _ in rows], [1, 2])
        self.assertEqual({str(r.repair_id) for _, r, _ in rows}, {first["repair_id"], second["repair_id"]})
        path, record, result = rows[0]
        self.assertIsNone(result)
        self.assertEqual((record.status, record.accepted, record.origin, record.provider_calls),
                         ("requires_human_edit", False, "source_candidate", 0))
        self.assertEqual(record.source_candidate_sha256, hashlib.sha256((self.attempt[0] / "candidate.json").read_bytes()).hexdigest())
        self.assertEqual(len(record.layout_adjustments), 2)
        self.assertEqual((path / "candidate.json").stat().st_mode & 0o777, 0o600)
        self.assertFalse(list((self.store.directory / "repairs").glob(".staging-*")))
        self.assertEqual(self.store.inspect()["scenes"][1]["status"], "failed")
        self.assertEqual(len(self.store.attempts()), 2)

    def test_human_edited_candidate_is_validated_accepted_and_continues_without_extra_calls(self):
        originals = tree(self.attempt[0])
        before = self.store.inspect()["maximum_attempted_calls"]
        with redirect_stdout(StringIO()) as out:
            code = main(["scene-repair", "--execution-dir", str(self.store.directory), "--scene-id", "scene-02",
                         "--candidate-file", str(self.edit()), "--accept"])
        self.assertEqual(code, 0)
        output = json.loads(out.getvalue())
        self.assertTrue(output["accepted"])
        self.assertEqual(output["origin"], "human_edit")
        self.assertEqual([c["change"] for c in output["content_changes"]], ["added"])
        self.assertEqual(tree(self.attempt[0]), originals)
        store = SceneStore(self.store.directory)
        selected = store.selected()[1]
        self.assertEqual(selected.repaired_from_attempt_id, self.attempt[1].attempt_id)
        self.assertEqual(selected.repair_method, "human_edit")
        self.assertIsNone(selected.usage)
        self.assertEqual(len(selected.layout_adjustments), 2)
        self.assertEqual(store.inspect()["scenes"][1]["status"], "completed")
        self.assertEqual(store.inspect()["maximum_attempted_calls"], before)
        self.assertEqual(SceneResult.model_validate_json(selected.model_dump_json()), selected)
        provider = MockAIProvider([mock_content(self.operation, f"scene-{i:02d}") for i in range(3, 7)])
        final = run_scenes(store, lambda *_: provider)
        self.assertEqual(len(provider.requests), 4)
        self.assertEqual(final["status"], "awaiting_human_review")
        self.assertEqual(json.loads(provider.requests[0].user_prompt)["completed_scene_continuity"][-1]["scene_id"], "scene-02")
        with self.assertRaises(VisualCompositionInputError):
            plan_repair(store, "scene-02")  # one accepted repair per failed attempt

    def test_human_wording_is_flagged_and_invalid_edits_are_refused(self):
        label = {"element_id": "note", "layer": 50, "box": {"x": 140, "y": 1180, "width": 800, "height": 90},
                 "component": {"type": "animated_text", "text": "Invented fact", "text_style": "body"},
                 "animations": [{"operation": "enter", "beat_id": "scene-02-beat-04", "start": 0.0, "end": 0.5}]}
        report, _ = plan_repair(self.store, "scene-02", self.edit(extra=label))
        self.assertEqual(report["status"], "validated")
        self.assertIn("new_text_requires_fact_review:Invented fact", report["review_warnings"])
        bad = {**label, "box": {"x": 140, "y": 1400, "width": 800, "height": 90}}
        report = save_repair(self.store, "scene-02", self.edit(extra=bad), accept=True)
        self.assertFalse(report["accepted"])
        self.assertIn("caption_safe_area_violation", report["after"]["codes"])
        self.assertEqual(self.store.repairs(), [])
        foreign = self.data / "foreign.json"
        foreign.write_text(json.dumps({"execution_id": "00000000-0000-4000-8000-000000000000",
                                       "content": json.loads(failing_pattern(self.operation, "scene-02"))}))
        with self.assertRaises(VisualCompositionInputError):
            plan_repair(self.store, "scene-02", foreign)

    def test_only_the_latest_failed_attempt_with_a_saved_candidate_is_repairable(self):
        with self.assertRaises(VisualCompositionInputError):
            plan_repair(self.store, "scene-01")  # completed
        with self.assertRaises(VisualCompositionInputError):
            plan_repair(self.store, "scene-03")  # never attempted
        (self.attempt[0] / "candidate.json").rename(self.data / "moved.json")
        with self.assertRaises(VisualCompositionInputError):
            plan_repair(self.store, "scene-02")

    def test_tampered_repair_or_source_candidate_is_rejected(self):
        save_repair(self.store, "scene-02", self.edit(), accept=True)
        path = self.store.repairs()[0][0]
        data = json.loads((path / "candidate.json").read_text())
        (path / "candidate.json").chmod(0o600)
        (path / "candidate.json").write_text(json.dumps({**data, "repair_id": "x"}))
        with self.assertRaises(CompositionStorageError):
            self.store.repairs()
        (path / "candidate.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))
        self.store.repairs()
        source = self.attempt[0] / "candidate.json"
        source.write_bytes(source.read_bytes() + b"\n")
        with self.assertRaises(CompositionStorageError):
            self.store.selected()

    def test_regeneration_after_a_repair_supersedes_it_without_fallback(self):
        save_repair(self.store, "scene-02", self.edit(), accept=True)
        run_scenes(self.store, lambda *_: MockAIProvider([failing_pattern(self.operation, "scene-02")]),
                   scene_id="scene-02", regenerate=True)
        self.assertIsNone(self.store.latest()["scene-02"])
        self.assertEqual(self.store.inspect()["scenes"][1]["status"], "failed")


class LiveCeilingRepairTests(unittest.TestCase):
    """The production situation: Scenes 01-04 done (Scene 02 via regeneration and
    text-fit recovery), Scene 05 failed on call 7, Scene 06 pending, ceiling 8."""

    def setUp(self):
        test_text_fit.TextRecoveryTests.setUp(self)

    content = test_text_fit.TextRecoveryTests.content

    def test_repair_spends_nothing_and_scene_06_uses_the_last_of_eight_calls(self):
        responses = [self.content("scene-01"), self.content("scene-02", overflow=True), self.content("scene-02", overflow=True),
                     self.content("scene-02", repairable=True), self.content("scene-03"), self.content("scene-04"),
                     failing_pattern(self.operation, "scene-05"), self.content("scene-06")]
        self.live_responses = responses
        operation, store, calls, factory = self.fixture(responses)
        run_scenes(store, factory, scene_id="scene-02", recover_text_fit=True)
        run_scenes(store, factory)
        ledger_path = Path(operation.spending_ledger_path)
        ledger_bytes = ledger_path.read_bytes()
        self.assertEqual(len(calls), 7)
        self.assertEqual(store.inspect()["scenes"][4]["status"], "failed")
        report = save_repair(store, "scene-05", human_edit(self.operation, "scene-05", self.data / "edit.json"), accept=True)
        self.assertTrue(report["accepted"])
        self.assertEqual(report["accounting"]["remaining_calls_by_attempt_count"], 1)
        self.assertEqual(report["accounting"]["pending_scenes"], ["scene-06"])
        self.assertEqual(ledger_path.read_bytes(), ledger_bytes)
        self.assertEqual(len(calls), 7)
        output = run_scenes(SceneStore(store.directory), factory)
        self.assertEqual(output["status"], "awaiting_human_review")
        self.assertEqual(len(calls), 8)
        records = SpendingLedger(ledger_path).records()
        self.assertEqual(len(records), 8)
        self.assertEqual({row.workflow_id for row in records}, {operation.execution_id})
        self.assertEqual(output["maximum_attempted_calls"], 8)
        self.assertEqual(output["offline_repairs_accepted"], 1)

    def fixture(self, responses):
        from types import SimpleNamespace
        from studioflow_ai.providers import OpenAIProvider, OpenAISettings
        from tests.test_visual_agent import VisualAgentTests
        request = VisualAgentTests.real_labeled_request(self)
        operation = SceneOperation(request=request, mode="live", spending_ledger_path=str(self.data / "spending.sqlite3"))
        store = SceneStore.create(self.data, operation)
        calls = []
        class Client:
            def with_options(inner, **options):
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


class SceneRepairParityTests(unittest.TestCase):
    """The same corpus runs in renderer/tests/sceneRepair.test.ts."""

    corpus = json.loads((CONTRACTS / "fixtures" / "scene-repair-cases.json").read_text())

    def test_each_stage_reports_exactly_its_codes(self):
        outline = StoryboardOutline.model_validate(self.corpus["outline"])
        for case in self.corpus["cases"]:
            with self.subTest(case=case["name"]):
                self.assertEqual(validate_composition(case["composition"], outline).codes, case["expect"])

    def test_deterministic_repair_reproduces_the_shared_corpus(self):
        outline = StoryboardOutline.model_validate(self.corpus["outline"])
        failed, partial, edited, accepted = (c["composition"] for c in self.corpus["cases"])
        self.assertEqual(len(failed["scenes"][0]["elements"]), 12)
        report, changes = fit_composition(failed, outline, policy="offline-repair-v1")
        self.assertEqual(report.composition.model_dump(mode="json"), partial)
        self.assertEqual([c.property for c in changes], ["component.text_style", "component.parts"])
        self.assertEqual(fit_composition(failed, outline)[1], ())  # generation policy blocked by coverage
        report, _ = fit_composition(edited, outline, policy="offline-repair-v1")
        self.assertEqual(report.composition.model_dump(mode="json"), accepted)
        texts = [e["component"].get("text") for e in partial["scenes"][0]["elements"]]
        self.assertEqual(texts, [e["component"].get("text") for e in failed["scenes"][0]["elements"]])


if __name__ == "__main__":
    unittest.main()
