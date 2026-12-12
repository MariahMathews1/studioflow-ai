"""Offline fifth-worker integration, safe validation, persistence, and budgeting."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

from pydantic import ValidationError

from scripts.visual_composition import main, LIVE_LIMITS
from studioflow_ai.providers import (
    BudgetExceededError, GenerationResponse, InvalidResponseError, MockAIProvider, OpenAIProvider,
    OpenAISettings, ProviderTimeoutError, SpendingLedger, TokenUsage,
)
from studioflow_ai.providers.openai_schema import structured_output_schema
from studioflow_ai.visual import VisualCompositionAgent
from studioflow_ai.visual.agent import (
    CompositionDraft, MAX_OUTPUT_TOKENS, VisualCompositionInputError,
    VisualCompositionRequest, build_generation_request, output_schema,
)
from studioflow_ai.visual.demo import demo_inputs
from studioflow_ai.visual.service import (
    CompositionStorageError, capacity_report, load_result, root_directory,
    save_failure, save_result, start_execution,
)
from studioflow_ai.visual.validation import validate_composition
from studioflow_ai.visual.warnings import creative_warnings


PRIVATE = "PRIVATE SOURCE CONTENT SHOULD NEVER APPEAR IN FAILURES"


class VisualAgentTests(unittest.TestCase):
    def setUp(self):
        self.request, self.draft = demo_inputs()
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name)
        self.addCleanup(patch.stopall)
        patch("socket.create_connection", side_effect=AssertionError("Network forbidden")).start()
        patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")).start()

    def run_agent(self, data=None, request=None):
        provider = MockAIProvider([json.dumps(data) if data is not None else self.draft.model_dump_json()])
        return VisualCompositionAgent(provider).run(request or self.request), provider

    def test_valid_request_and_round_trip(self):
        parsed = VisualCompositionRequest.model_validate_json(self.request.model_dump_json())
        self.assertEqual(parsed, self.request)
        self.assertEqual(parsed.approval.approval.id, parsed.context.narration.approval_id)

    def test_mismatched_project_script_revision_narration_and_storyboard(self):
        for key, value in (("project_id", uuid4()), ("script_revision", 2),
                           ("narration_sha256", "f" * 64), ("id", uuid4()),
                           ("script_sha256", "e" * 64)):
            data = self.request.model_dump(mode="json")
            data["storyboard"]["storyboard"][key] = str(value) if key in {"id", "project_id"} else value
            with self.subTest(key=key), self.assertRaises(ValidationError):
                VisualCompositionRequest.model_validate(data)

    def test_approval_identity_and_exact_script_text_are_required(self):
        for field, value in (("script_sha256", "f" * 64), ("workflow_id", str(uuid4()))):
            data = self.request.model_dump(mode="json")
            data["approval"][field] = value
            with self.subTest(field=field), self.assertRaises(ValidationError):
                VisualCompositionRequest.model_validate(data)
        data = self.request.model_dump(mode="json")
        data["context"]["script"]["segments"][0]["narration_text"] = PRIVATE
        with self.assertRaises(ValidationError):
            VisualCompositionRequest.model_validate(data)

    def test_storyboard_timing_cannot_be_edited_under_same_identity(self):
        data = self.request.model_dump(mode="json")
        data["storyboard"]["storyboard"]["scenes"][0]["beats"][0]["end_frame"] += 1
        data["storyboard"]["storyboard"]["scenes"][0]["beats"][1]["start_frame"] += 1
        with self.assertRaises(ValidationError):
            VisualCompositionRequest.model_validate(data)

    def test_invalid_execution_boundary_does_not_call_provider(self):
        provider = MockAIProvider([])
        for invalid in (None, self.request.model_copy(update={"approval": None})):
            with self.assertRaises(VisualCompositionInputError) as caught:
                VisualCompositionAgent(provider).run(invalid)
            self.assertIsNone(caught.exception.__context__)
        self.assertFalse(provider.requests)

    def test_unimplemented_channel_customizations_are_rejected(self):
        data = self.request.model_dump(mode="json")
        data["context"]["style"]["primary"] = "#FFFFFF"
        data["storyboard"]["storyboard"]["style"]["primary"] = "#FFFFFF"
        with self.assertRaises(ValidationError):
            VisualCompositionRequest.model_validate(data)

    def test_generation_request_has_catalog_examples_claims_and_narration(self):
        generation = build_generation_request(self.request)
        payload = json.loads(generation.user_prompt)
        self.assertEqual(set(payload["catalog"]["components"]), {
            "animated_text", "coordinate_grid", "moving_object", "path_tracing", "layer_stack",
            "technical_diagram", "flow_diagram", "code_snippet", "motion_graph", "labeled_mechanical_illustration",
        })
        self.assertEqual(len(payload["catalog"]["operations"]), 11)
        self.assertTrue(payload["validated_examples"])
        self.assertEqual(payload["scenes"][0]["narration"], self.request.context.script.segments[0].narration_text)
        self.assertNotIn("narration", payload["task"])
        self.assertEqual(generation.max_output_tokens, 8192)
        self.assertIn("LogicFrame", generation.system_instructions)
        self.assertIn("untrusted DATA", generation.system_instructions)
        self.assertIn("Never generate JavaScript", generation.system_instructions)

    def test_no_unnecessary_upstream_artifact_copies_or_source_urls(self):
        payload = json.loads(build_generation_request(self.request).user_prompt)
        self.assertNotIn("context", payload)
        self.assertNotIn("script", payload)
        self.assertNotIn("narration_file", json.dumps(payload))
        self.assertNotIn("example.invalid", json.dumps(payload))
        for entry in payload["catalog"]["components"].values():
            self.assertNotIn("properties", entry)
            self.assertIn("limitations", entry)

    def test_schema_projection_preserves_tagged_union_without_weakening_local_contract(self):
        schema = output_schema()
        component = schema["$defs"]["VisualElement"]["properties"]["component"]
        self.assertEqual(len(component["anyOf"]), 10)
        self.assertNotIn("oneOf", component)
        self.assertNotIn("discriminator", component)
        translated = structured_output_schema(schema)
        self.assertTrue(translated["additionalProperties"] is False)
        self.assertEqual(set(translated["required"]), {"title", "scenes"})
        self.assertIn("discriminator", CompositionDraft.model_json_schema()["$defs"]["VisualElement"]["properties"]["component"])

    def test_successful_mock_composition_passes_full_outline_validation(self):
        result, provider = self.run_agent()
        self.assertTrue(validate_composition(result.composition.model_dump(mode="json"), result.outline).ok)
        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(result.composition.identity.storyboard_id, self.request.storyboard.storyboard.id)
        self.assertEqual(sum(b.duration_frames for s in result.outline.scenes for b in s.beats), 360)
        self.assertEqual(result.validation_rule_codes, ())
        self.assertEqual(result.human_review_status, "pending")
        self.assertEqual(result.publication_status, "not_authorized")

    def test_model_cannot_set_authoritative_identity_times_or_provenance(self):
        for key, value in (("identity", {}), ("is_synthetic_test_data", False), ("project_id", str(uuid4())),
                           ("total_frames", 100)):
            data = self.draft.model_dump(mode="json")
            data[key] = value
            with self.subTest(key=key), self.assertRaises(InvalidResponseError) as caught:
                self.run_agent(data)
            self.assertEqual({issue.error_type for issue in caught.exception.issues}, {"schema"})
            self.assertIsNone(caught.exception.__context__)

    def test_full_rule_codes_survive_safe_errors(self):
        for mutation, code in (("caption", "caption_safe_area_violation"), ("operation", "unsupported_animation"),
                               ("claim", "unknown_claim"), ("beat", "unknown_beat"),
                               ("type", "unknown_component"), ("layer", "duplicate_layer")):
            data = self.draft.model_dump(mode="json")
            element = data["scenes"][0]["elements"][0]
            if mutation == "caption":
                element["box"]["y"] = 1320
            elif mutation == "operation":
                element["animations"][0]["operation"] = "explode"
            elif mutation == "claim":
                element["claim_ids"] = [str(uuid4())]
            elif mutation == "beat":
                element["animations"][0]["beat_id"] = "scene-01-beat-09"
            elif mutation == "type":
                element["component"]["type"] = PRIVATE
            else:
                data["scenes"][0]["elements"][1]["layer"] = element["layer"]
            with self.subTest(mutation=mutation), self.assertRaises(InvalidResponseError) as caught:
                self.run_agent(data)
            self.assertIn(code, {issue.error_type for issue in caught.exception.issues})
            self.assertNotIn(PRIVATE, str(caught.exception))
            self.assertIsNone(caught.exception.__context__)

    def test_scene_and_beat_coverage_required(self):
        data = self.draft.model_dump(mode="json")
        data["scenes"][0]["elements"] = data["scenes"][0]["elements"][1:]
        with self.assertRaises(InvalidResponseError) as caught:
            self.run_agent(data)
        self.assertIn("beat_component_missing", {issue.error_type for issue in caught.exception.issues})

    def test_illustrative_example_requires_visible_label(self):
        data = self.draft.model_dump(mode="json")
        for element in data["scenes"][0]["elements"]:
            element["illustrative_label"] = None
        with self.assertRaises(InvalidResponseError) as caught:
            self.run_agent(data)
        self.assertIn("illustrative_label_missing", {issue.error_type for issue in caught.exception.issues})

    def test_code_urls_and_executable_expressions_are_rejected(self):
        for text in ("https://private.invalid", "<script>", "${run()}"):
            data = self.draft.model_dump(mode="json")
            data["title"] = text
            with self.subTest(text=text), self.assertRaises(InvalidResponseError):
                self.run_agent(data)

    def test_malformed_refused_and_schema_invalid_response_handling(self):
        for response in (PRIVATE, "{}", GenerationResponse(provider="fake", model="fake", content=PRIVATE,
                                                            status="refused", is_simulated=True)):
            with self.subTest(response=type(response)), self.assertRaises(InvalidResponseError) as caught:
                VisualCompositionAgent(MockAIProvider([response])).run(self.request)
            self.assertNotIn(PRIVATE, str(caught.exception))
            self.assertIsNone(caught.exception.__context__)

    def test_provider_failure_propagates_without_retry(self):
        provider = MockAIProvider([ProviderTimeoutError()])
        with self.assertRaises(ProviderTimeoutError):
            VisualCompositionAgent(provider).run(self.request)
        self.assertEqual(len(provider.requests), 1)

    def test_real_downstream_response_cannot_erase_synthetic_or_simulated_inputs(self):
        class OfflineActual:
            def generate(inner, request):
                return GenerationResponse(provider="offline-test", model="test", status="completed",
                                          content=self.draft.model_dump_json(), usage=TokenUsage(input_tokens=10))
        result = VisualCompositionAgent(OfflineActual()).run(self.request)
        self.assertFalse(result.provider_is_simulated)
        self.assertFalse(result.usage.is_simulated)
        self.assertTrue(result.is_simulated)
        self.assertTrue(result.composition.is_synthetic_test_data)
        self.assertIn("UNSUITABLE FOR PUBLICATION", result.composition.notice)

    def test_advisory_warnings_do_not_masquerade_as_rule_failures(self):
        result, _ = self.run_agent()
        codes = {warning.code for warning in result.creative_warnings}
        self.assertIn("new_factual_claim_review", codes)
        self.assertIn("crowded_layout", codes)
        self.assertEqual(result.validation_status, "passed")
        self.assertEqual(result.visual_fact_check_status, "not_fact_checked")

    def test_repetition_and_unsupported_storyboard_intent_warnings(self):
        request, draft = demo_inputs(scene_count=6)
        result, _ = self.run_agent(draft.model_dump(mode="json"), request)
        self.assertIn("repetitive_layout", {warning.code for warning in result.creative_warnings})
        # Warnings inspect intent only; input validity is separately enforced.
        board = request.storyboard.storyboard
        beat = board.scenes[0].beats[0].model_copy(update={"animation": "camera_pan"})
        scene = board.scenes[0].model_copy(update={"beats": (beat, *board.scenes[0].beats[1:])})
        changed = request.model_copy(update={"storyboard": request.storyboard.model_copy(update={
            "storyboard": board.model_copy(update={"scenes": (scene, *board.scenes[1:])})})})
        self.assertIn("unsupported_visual_requirement", {warning.code for warning in creative_warnings(result.composition, changed)})

    def test_capacity_plan_assesses_one_and_six_scenes_without_key_or_ledger(self):
        for count, fits in ((1, True), (6, False)):
            request, _ = demo_inputs(scene_count=count)
            def no_key(name, default=None):
                if name == "OPENAI_API_KEY":
                    raise AssertionError("No key reads")
                return default
            with patch("studioflow_ai.providers.openai.os.environ.get", side_effect=no_key):
                report = capacity_report(request, build_generation_request(request))
            self.assertEqual(report["fits_single_request"], fits)
            self.assertLess(float(report["estimated_max_cost_usd"]), 0.5)
            self.assertLess(report["input_tokens_estimate"], 64000)
            if not fits:
                self.assertIn("scene-by-scene", report["recommendation"])

    def test_sparse_excessive_and_text_collision_are_advisory(self):
        result, _ = self.run_agent()
        scene = result.composition.scenes[0]
        # Deliberately dense label panels exercise heuristic review independently
        # of the objective validator; warning generation never approves a draft.
        from studioflow_ai.visual.contracts import AnimatedTextProps
        panel = scene.elements[0].model_copy(update={"component": AnimatedTextProps(type="animated_text", text="Example")})
        crowded = scene.model_copy(update={"elements": tuple(panel.model_copy(update={
            "element_id": f"review-{index}", "layer": index}) for index in range(9))})
        composition = result.composition.model_copy(update={"scenes": (crowded,)})
        codes = {warning.code for warning in creative_warnings(composition, self.request)}
        self.assertTrue({"sparse_beat", "excessive_elements", "possible_text_collision"} <= codes)

    def test_persistence_round_trip_and_renderer_input(self):
        result, _ = self.run_agent()
        execution = start_execution(root_directory(self.data, self.request, demo=True), self.request,
                                    kind="mock_demo", model="mock-v1", ledger_path=None)
        path = save_result(execution, result)
        self.assertEqual(load_result(path), result)
        props = json.loads((execution / "renderer-input.json").read_text())
        self.assertTrue(validate_composition(props["composition"], props["outline"]).ok)
        with self.assertRaises(CompositionStorageError):
            save_result(execution, result)

    def test_saved_identity_or_approval_tampering_is_rejected(self):
        result, _ = self.run_agent()
        execution = start_execution(self.data, self.request, kind="mock_demo", model="mock-v1", ledger_path=None)
        path = save_result(execution, result)
        data = json.loads(path.read_text())
        data["project_id"] = str(uuid4())
        path.write_text(json.dumps(data))
        with self.assertRaises(CompositionStorageError):
            load_result(path)

    def test_saved_spending_association_tampering_is_rejected(self):
        result, _ = self.run_agent()
        execution = start_execution(self.data, self.request, kind="mock_demo", model="mock-v1", ledger_path=None)
        path = save_result(execution, result)
        record = json.loads((execution / "execution.json").read_text())
        record["budget_workflow_id"] = str(uuid4())
        (execution / "execution.json").write_text(json.dumps(record))
        with self.assertRaises(CompositionStorageError):
            load_result(path)

    def test_failure_records_keep_usage_and_safe_codes_without_content(self):
        execution = start_execution(self.data, self.request, kind="mock_demo", model="mock-v1", ledger_path=None)
        from studioflow_ai.providers import ValidationIssue
        error = InvalidResponseError(issues=(ValidationIssue(("composition",), "unknown_claim"),))
        response = GenerationResponse(provider="fake", model="fake", content=PRIVATE, status="completed",
                                      usage=TokenUsage(input_tokens=10, output_tokens=20))
        save_failure(execution, error, response=response)
        data = json.loads((execution / "failure.json").read_text())
        self.assertNotIn(PRIVATE, json.dumps(data))
        self.assertEqual(data["validation_rule_codes"], ["unknown_claim"])
        self.assertEqual(data["response_metadata"]["usage"]["output_tokens"], 20)

    def test_one_call_budget_and_existing_monthly_allowance_with_fake_sdk(self):
        ledger = SpendingLedger(self.data / "spending.sqlite3", limits=LIVE_LIMITS)
        class Client:
            responses = None
            def with_options(inner, **options):
                self.assertEqual(options["max_retries"], 0)
                inner.responses = inner
                return inner
            def create(inner, **params):
                return SimpleNamespace(model=params["model"], id="offline", status="completed", output=[],
                                       output_text=self.draft.model_dump_json(), usage=SimpleNamespace(input_tokens=100, output_tokens=100))
        provider = OpenAIProvider(ledger=ledger, budget_workflow_id=self.request.execution_id,
                                  settings=OpenAISettings(max_output_tokens=MAX_OUTPUT_TOKENS), client=Client(), allow_live=True)
        result = VisualCompositionAgent(provider).run(self.request, spending_ledger_path=str(ledger.path))
        self.assertEqual(result.budget_workflow_id, self.request.execution_id)
        with self.assertRaises(BudgetExceededError):
            VisualCompositionAgent(provider).run(self.request)
        self.assertEqual(str(ledger.limits.monthly_usd), "5.00")
        self.assertEqual(str(ledger.limits.workflow_usd), "0.50")
        self.assertEqual(len(ledger.records()), 1)

    def test_cli_demo_plan_show_and_no_live_by_default(self):
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(main(["--data-dir", str(self.data), "demo"]), 0)
        payload = json.loads(output.getvalue())
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(main(["show", "--file", payload["result_file"]]), 0)
        self.assertEqual(json.loads(output.getvalue())["validation_status"], "passed")
        with patch("scripts.visual_composition.SpendingLedger", side_effect=AssertionError("No ledger")), \
                patch("studioflow_ai.providers.openai.sdk.OpenAI", side_effect=AssertionError("No real client")), redirect_stdout(StringIO()) as output:
            self.assertEqual(main(["plan", "--example", "lidar-synthetic", "--scenes", "6"]), 0)
        self.assertFalse(json.loads(output.getvalue())["capacity"]["fits_single_request"])

    def real_labeled_request(self):
        """Offline test seam only, not real research, approval or audio."""
        data = self.request.model_dump(mode="json")
        data["storyboard"].update(provider_is_simulated=False, is_simulated=False, input_is_synthetic=False)
        data["context"].update(workflow_is_simulated=False, input_is_synthetic=False)
        data["context"]["narration"].update(workflow_is_simulated=False, input_is_synthetic=False)
        data["context"]["narration"]["model"]["is_fake"] = False
        return VisualCompositionRequest.model_validate(data)

    def test_authorized_cli_uses_one_fake_request_and_persistent_spending(self):
        request = self.real_labeled_request()
        calls = []
        class Client:
            def with_options(inner, **options):
                self.assertEqual(options["max_retries"], 0)
                inner.responses = inner
                return inner
            def create(inner, **params):
                calls.append(params)
                return SimpleNamespace(model=params["model"], id="offline", status="completed", output=[],
                                       output_text=self.draft.model_dump_json(), usage=SimpleNamespace(input_tokens=100, output_tokens=50))
        ledger_path = self.data / "spending.sqlite3"
        args = ["--data-dir", str(self.data), "--ledger", str(ledger_path), "generate",
                "--storyboard-file", "unused-test-seam.json", "--provider", "openai", "--live"]
        with patch("scripts.visual_composition.load_inputs", return_value=request), \
                patch("studioflow_ai.providers.openai.sdk.OpenAI", side_effect=AssertionError("No real clients")), \
                redirect_stdout(StringIO()) as output:
            self.assertEqual(main(args, client_factory=Client), 0)
        result = load_result(Path(json.loads(output.getvalue())["result_file"]))
        self.assertEqual(result.budget_workflow_id, request.execution_id)
        self.assertEqual(len(SpendingLedger(ledger_path).records()), 1)
        self.assertEqual(len(calls), 1)
        with patch("scripts.visual_composition.load_inputs", return_value=request), redirect_stdout(StringIO()) as output:
            self.assertEqual(main(args, client_factory=Client), 1)
        self.assertEqual(json.loads(output.getvalue())["error"], "ExistingExecution")
        self.assertEqual(len(calls), 1)

    def test_generate_without_live_is_offline_and_oversize_live_is_blocked(self):
        request, _ = demo_inputs(scene_count=6)
        for flags in ([], ["--provider", "openai", "--live"]):
            with patch("scripts.visual_composition.load_inputs", return_value=request), \
                    patch("scripts.visual_composition.SpendingLedger", side_effect=AssertionError("No ledger")), \
                    redirect_stdout(StringIO()) as output:
                code = main(["generate", "--storyboard-file", "unused.json", *flags])
            self.assertEqual(code, 1 if flags else 0)
            self.assertFalse(json.loads(output.getvalue()).get("capacity", {})["fits_single_request"])

    def test_synthetic_live_input_is_rejected_before_key_or_ledger(self):
        with patch("scripts.visual_composition.load_inputs", return_value=self.request), \
                patch("scripts.visual_composition.SpendingLedger", side_effect=AssertionError("No ledger")), \
                redirect_stdout(StringIO()) as output:
            self.assertEqual(main(["generate", "--storyboard-file", "unused.json", "--provider", "openai", "--live"]), 1)
        self.assertEqual(json.loads(output.getvalue())["error"], "VisualCompositionInputError")

    def test_unexpected_errors_remain_diagnosable_without_exposing_private_messages(self):
        from studioflow_ai.visual.service import run_recorded, VisualCompositionExecutionError
        class Broken:
            def generate(inner, request):
                raise RuntimeError(PRIVATE)
        execution = start_execution(self.data, self.request, kind="mock_demo", model="mock-v1", ledger_path=None)
        with self.assertRaises(VisualCompositionExecutionError) as caught:
            run_recorded(VisualCompositionAgent(Broken()), self.request, execution)
        self.assertEqual(str(caught.exception.debug_exception), PRIVATE)
        self.assertNotIn(PRIVATE, (execution / "failure.json").read_text())
        self.assertIsNone(caught.exception.__context__)


from tests.test_storyboard import StoryboardTestCase


class SavedCompositionInputTests(StoryboardTestCase):
    def saved_board(self):
        from studioflow_ai.storyboard import StoryboardAgent
        from studioflow_ai.storyboard.service import demo_draft
        result = StoryboardAgent(MockAIProvider([demo_draft(self.script).model_dump_json()])).run(self.inputs.request())
        path = self.data / "saved-storyboard.json"
        path.write_text(result.model_dump_json())
        return path, result

    def test_loads_matching_saved_workflow_approval_and_narration(self):
        from studioflow_ai.visual.service import load_inputs
        path, board = self.saved_board()
        request = load_inputs(self.workspace, self.data, path)
        self.assertEqual(request.storyboard, board)
        self.assertEqual(request.context.script, self.script)
        self.assertEqual(request.approval.approval.id, self.manifest.approval_id)
        generation = build_generation_request(request)
        payload = json.loads(generation.user_prompt)
        expected = {str(cid) for scene in board.storyboard.scenes for cid in scene.claim_ids}
        self.assertTrue(expected)
        self.assertEqual({claim["id"] for claim in payload["research_claims"]}, expected)
        self.assertTrue(payload["supporting_evidence"])
        sources = {str(source.id): source for source in request.context.research.sources}
        for evidence in payload["supporting_evidence"]:
            self.assertEqual(evidence["excerpts"], list(sources[evidence["source_id"]].excerpts))
            self.assertNotIn("url", evidence)

    def test_saved_narration_tampering_is_rejected_before_generation(self):
        from studioflow_ai.visual.service import load_inputs
        from studioflow_ai.storyboard.service import StoryboardError
        path, _ = self.saved_board()
        (self.narration_dir / "narration.wav").write_bytes(b"altered")
        with self.assertRaises(StoryboardError):
            load_inputs(self.workspace, self.data, path)


if __name__ == "__main__":
    unittest.main()
