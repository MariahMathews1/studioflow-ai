"""Bounded offline scene generation, partial history, accounting and assembly."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

from pydantic import ValidationError

from scripts.visual_composition import main
from scripts.visual_scenes import mock_content
from studioflow_ai.providers import (BudgetExceededError, BudgetLimits, GenerationResponse, InvalidResponseError,
                                    MockAIProvider, OpenAIProvider, OpenAISettings, ProviderTimeoutError, SpendingLedger, TokenUsage)
from studioflow_ai.providers.openai_schema import structured_output_schema
from studioflow_ai.visual.agent import VisualCompositionInputError
from studioflow_ai.visual.demo import demo_inputs
from studioflow_ai.visual.scene_agent import (CONTINUITY_BYTES, RecurringGraphic, SceneCompositionAgent, SceneOperation,
                                           SceneRequest, SceneResult, build_scene_request, continuity_summary)
from studioflow_ai.visual.scene_store import SceneStore
from studioflow_ai.visual.scene_workflow import assemble_saved, assemble_scenes, plan_scenes, run_scenes, scene_limits
from studioflow_ai.visual.service import CompositionStorageError, VisualCompositionExecutionError, load_result
from studioflow_ai.visual.validation import validate_composition


PRIVATE = "PRIVATE PROMPT MUST NOT LEAK"


class VisualSceneTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name)
        self.request, _ = demo_inputs(scene_count=6)
        self.operation = SceneOperation(request=self.request, recurring_objects=(
            RecurringGraphic(object_key="ray", label="Illustrative ray", component="path_tracing", color="accent"),))
        self.addCleanup(patch.stopall)
        patch("socket.create_connection", side_effect=AssertionError("Network forbidden")).start()
        patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")).start()
        patch("studioflow_ai.providers.openai.sdk.OpenAI", side_effect=AssertionError("Real SDK client forbidden")).start()

    def store(self):
        return SceneStore.create(self.data, self.operation)

    def agent_result(self, sid="scene-01", *, previous=(), content=None):
        provider = MockAIProvider([content if content is not None else mock_content(self.operation, sid)])
        request = SceneRequest(operation=self.operation, scene_id=sid, previous_scenes=previous)
        return SceneCompositionAgent(provider).run(request), provider

    def complete(self, store=None):
        store = store or self.store()
        provider = MockAIProvider([mock_content(self.operation, sid) for sid in store.scene_ids])
        output = run_scenes(store, lambda *_: provider)
        return store, provider, output

    def test_scene_request_rejects_unknown_scene_and_incompatible_context(self):
        with self.assertRaises(ValidationError):
            SceneRequest(operation=self.operation, scene_id="scene-99")
        invalid = self.request.model_copy(update={"execution_id": "bad"})
        with self.assertRaises(ValidationError):
            SceneOperation(request=invalid)

    def test_live_operation_cannot_consume_synthetic_inputs(self):
        with self.assertRaises(ValidationError):
            SceneOperation(request=self.request, mode="live", spending_ledger_path="unused.sqlite3")

    def test_prompt_has_compact_shared_context_and_only_target_narration(self):
        first, _ = self.agent_result()
        generation = build_scene_request(SceneRequest(operation=self.operation, scene_id="scene-02", previous_scenes=(first,)))
        payload = json.loads(generation.user_prompt)
        self.assertEqual(payload["scene"]["scene_id"], "scene-02")
        self.assertNotIn("context", payload)
        self.assertNotIn("script", payload)
        self.assertEqual(len(payload["shared_context"]["catalog"]["components"]), 10)
        self.assertEqual(len(payload["shared_context"]["catalog"]["operations"]), 11)
        self.assertEqual(len(payload["shared_context"]["storyboard_summary"]), 6)
        self.assertEqual(payload["shared_context"]["recurring_objects"][0]["object_key"], "ray")
        self.assertEqual(payload["completed_scene_continuity"][0]["scene_id"], "scene-01")
        self.assertIn("untrusted DATA", generation.system_instructions)
        self.assertIn("ONE scene", generation.system_instructions)
        self.assertNotIn(PRIVATE, generation.system_instructions)
        translated = structured_output_schema(generation.output_schema)
        self.assertEqual(set(translated["properties"]), {"elements", "object_bindings"})
        self.assertEqual(generation.max_output_tokens, 4096)

    def test_continuity_context_is_bounded_and_rejects_wrong_execution(self):
        first, _ = self.agent_result()
        summary = continuity_summary((first,))
        self.assertLessEqual(len(json.dumps(summary).encode()), CONTINUITY_BYTES)
        other = first.model_copy(update={"execution_id": uuid4()})
        with self.assertRaises(ValidationError):
            SceneRequest(operation=self.operation, scene_id="scene-02", previous_scenes=(other,))
        with self.assertRaises(ValidationError):
            SceneRequest(operation=self.operation, scene_id="scene-01", previous_scenes=(first,))

    def test_scene_ids_timing_and_segment_identity_are_authoritative(self):
        result, provider = self.agent_result()
        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(result.scene.scene_id, "scene-01")
        self.assertEqual(result.segment_id, self.request.context.script.segments[0].id)
        self.assertEqual(result.identity.storyboard_id, self.request.storyboard.storyboard.id)
        self.assertTrue(all(e.element_id.startswith("s01_e") for e in result.scene.elements))
        self.assertEqual(SceneResult.model_validate_json(result.model_dump_json()), result)
        self.assertEqual(result.human_review_status, "pending")
        self.assertEqual(result.publication_status, "not_authorized")

    def test_model_cannot_override_identity_or_scene_times(self):
        for key in ("scene_id", "identity", "start_frame", "script_id", "narration"):
            content = json.loads(mock_content(self.operation, "scene-01"))
            content[key] = PRIVATE
            with self.subTest(key=key), self.assertRaises(InvalidResponseError) as caught:
                self.agent_result(content=json.dumps(content))
            self.assertNotIn(PRIVATE, str(caught.exception))

    def test_invalid_scene_component_geometry_coverage_and_safe_area_codes(self):
        changes = [
            (lambda d: d["elements"][0]["component"].update(type="magic"), "unknown_component"),
            (lambda d: d["elements"][0]["box"].update(y=1400), "caption_safe_area_violation"),
            (lambda d: d["elements"][0]["animations"][0].update(beat_id="scene-02-beat-01"), "unknown_beat"),
            (lambda d: d["elements"].pop(0), "beat_component_missing"),
            (lambda d: d["elements"][0]["animations"][0].update(operation="explode"), "unsupported_animation"),
            (lambda d: d["elements"][0].update(claim_ids=[str(uuid4())]), "unknown_claim"),
        ]
        for mutate, code in changes:
            content = json.loads(mock_content(self.operation, "scene-01"))
            mutate(content)
            with self.subTest(code=code), self.assertRaises(InvalidResponseError) as caught:
                self.agent_result(content=json.dumps(content))
            self.assertIn(code, {i.error_type for i in caught.exception.issues})

    def test_fabricated_and_duplicate_recurring_bindings_fail(self):
        for bindings in ([{"object_key": "invented", "element_id": "missing"}],
                         [{"object_key": "ray", "element_id": "missing"}]):
            content = json.loads(mock_content(self.operation, "scene-01"))
            content["object_bindings"] = bindings
            with self.assertRaises(InvalidResponseError):
                self.agent_result(content=json.dumps(content))

    def test_malformed_refused_and_schema_invalid_outputs(self):
        for content in ("{", "{}", GenerationResponse(content="", provider="fake", model="fake", status="refused")):
            provider = MockAIProvider([content])
            with self.assertRaises(InvalidResponseError):
                SceneCompositionAgent(provider).run(SceneRequest(operation=self.operation, scene_id="scene-01"))
            self.assertEqual(len(provider.requests), 1)

    def test_complete_sequence_order_and_renderer_export(self):
        store, provider, output = self.complete()
        self.assertEqual(output["status"], "awaiting_human_review")
        self.assertEqual([json.loads(r.user_prompt)["scene"]["scene_id"] for r in provider.requests], store.scene_ids)
        self.assertEqual([row[1].previous_attempt_ids for row in store.attempts()][1], (store.selected()[0].attempt_id,))
        props = json.loads(Path(output["renderer_input"]).read_text())
        self.assertTrue(validate_composition(props["composition"], props["outline"]).ok)
        self.assertEqual(len({e["element_id"] for s in props["composition"]["scenes"] for e in s["elements"]}), 24)
        self.assertTrue(props["composition"]["is_synthetic_test_data"])
        self.assertIsNone(load_result(Path(output["result_file"])).usage)
        self.assertEqual(len(SceneStore(store.directory).selected()), 6)

    def test_assembly_is_deterministic_and_orders_inputs(self):
        store, _, _ = self.complete()
        expected = assemble_scenes(self.operation, store.selected())
        reordered = assemble_scenes(self.operation, tuple(reversed(store.selected())))
        self.assertEqual(expected.composition, reordered.composition)
        self.assertEqual(expected.outline, reordered.outline)

    def test_missing_duplicate_and_wrong_revision_scenes_cannot_assemble(self):
        store, _, _ = self.complete()
        results = store.selected()
        for invalid in (results[:-1], (results[0], *results[:-1])):
            with self.assertRaises(InvalidResponseError):
                assemble_scenes(self.operation, invalid)
        with self.assertRaises(VisualCompositionInputError):
            assemble_scenes(self.operation, (results[0].model_copy(update={"script_revision": 99}), *results[1:]))

    def test_middle_failure_preserves_success_and_never_retries_implicitly(self):
        store = self.store()
        provider = MockAIProvider([mock_content(self.operation, sid) for sid in store.scene_ids[:2]] + [ProviderTimeoutError()])
        output = run_scenes(store, lambda *_: provider)
        self.assertEqual(output["status"], "failed")
        self.assertEqual(len(store.selected()), 2)
        self.assertEqual(len(provider.requests), 3)
        self.assertEqual(output["scenes"][3]["status"], "pending")
        stopped = run_scenes(SceneStore(store.directory), lambda *_: self.fail("No automatic retry"))
        self.assertIn("action_required", stopped)

    def test_explicit_failed_scene_regeneration_then_remaining_sequence(self):
        store = self.store()
        provider = MockAIProvider([mock_content(self.operation, "scene-01"), ProviderTimeoutError()])
        run_scenes(store, lambda *_: provider)
        earlier = store.selected()[0]
        run_scenes(store, lambda *_: MockAIProvider([mock_content(self.operation, "scene-02")]), scene_id="scene-02", regenerate=True)
        self.assertEqual(store.selected()[0], earlier)
        provider = MockAIProvider([mock_content(self.operation, sid) for sid in store.scene_ids[2:]])
        output = run_scenes(store, lambda *_: provider)
        self.assertEqual(output["status"], "awaiting_human_review")
        self.assertEqual(output["maximum_attempted_calls"], 7)
        self.assertEqual(len(store.attempts()), 7)

    def test_successful_scene_regeneration_preserves_versions_and_warns_stale_context(self):
        store, _, output = self.complete()
        old_file = Path(output["result_file"])
        before, selected = old_file.read_bytes(), store.selected()
        run_scenes(store, lambda *_: MockAIProvider([mock_content(self.operation, "scene-01")]), scene_id="scene-01", regenerate=True)
        self.assertNotEqual(store.selected()[0].attempt_id, selected[0].attempt_id)
        self.assertEqual(store.selected()[1:], selected[1:])
        new = assemble_saved(store)
        self.assertNotEqual(new["result_file"], str(old_file))
        self.assertEqual(old_file.read_bytes(), before)
        self.assertIn("stale_continuity_context", {w["code"] for w in new["creative_warnings"]})
        with self.assertRaises(VisualCompositionInputError):
            run_scenes(store, lambda *_: self.fail("Only one regeneration grant"), scene_id="scene-01", regenerate=True)

    def test_failed_regeneration_keeps_previously_valid_scene_and_cost_history(self):
        store, _, _ = self.complete()
        before = store.selected()
        output = run_scenes(store, lambda *_: MockAIProvider([ProviderTimeoutError()]), scene_id="scene-01", regenerate=True)
        self.assertEqual(output["status"], "failed")
        self.assertEqual(store.selected(), before)
        self.assertEqual(len(output["scenes"][0]["attempts"]), 2)
        with self.assertRaises(InvalidResponseError):
            assemble_saved(store)

    def test_quality_reports_repetition_crowding_and_factual_label_review(self):
        _, _, output = self.complete()
        codes = {w["code"] for w in output["creative_warnings"]}
        self.assertTrue({"repetitive_layout", "crowded_layout", "new_factual_claim_review"} <= codes)

    def test_continuity_palette_change_warns_without_weakening_validation(self):
        store, _, _ = self.complete()
        results = list(store.selected())
        scene = results[1].scene
        ray = next(e for e in scene.elements if e.component.type == "path_tracing")
        changed = ray.model_copy(update={"component": ray.component.model_copy(update={"color_role": "secondary"})})
        results[1] = results[1].model_copy(update={"scene": scene.model_copy(update={"elements": tuple(changed if e == ray else e for e in scene.elements)})})
        composed = assemble_scenes(self.operation, tuple(results))
        self.assertIn("visual_continuity_inconsistency", {w.code for w in composed.creative_warnings})
        self.assertEqual(composed.validation_status, "passed")

    def test_capacity_costs_and_default_three_call_policy_remain_bounded(self):
        plan = plan_scenes(self.operation)
        self.assertTrue(plan["fits_operation_allowance"])
        self.assertTrue(plan["capacity_fits"])
        self.assertEqual(plan["budget"]["max_calls_per_workflow"], 6)
        self.assertEqual(BudgetLimits().max_calls_per_workflow, 3)
        self.assertEqual(scene_limits(self.operation, 1).max_calls_per_workflow, 7)
        with self.assertRaises(VisualCompositionInputError):
            scene_limits(self.operation, 7)
        self.assertFalse(plan_scenes(self.operation.model_copy(update={"max_output_tokens": 512}))["capacity_fits"])
        oversized = self.operation.model_copy(update={"max_output_tokens": 8192})
        self.assertFalse(plan_scenes(oversized)["fits_operation_allowance"])

    def test_oversized_plan_blocks_before_any_provider_or_attempt(self):
        self.operation = self.operation.model_copy(update={"max_output_tokens": 8192})
        store = self.store()
        result = run_scenes(store, lambda *_: self.fail("No over-budget call"))
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(store.attempts(), [])

    def real_labeled_operation(self):
        # Unit-test seam ONLY: fixture remains fictional, never sent to network.
        from tests.test_visual_agent import VisualAgentTests
        request = VisualAgentTests.real_labeled_request(self)
        return SceneOperation(request=request, mode="live", spending_ledger_path=str(self.data / "spending.sqlite3"),
                              recurring_objects=self.operation.recurring_objects)

    def live_factory(self, operation, *, unknown_usage=False, expensive=False, malformed=False):
        test = self
        class Client:
            def with_options(inner, **options):
                test.assertEqual(options["max_retries"], 0)
                inner.responses = inner
                return inner
            def create(inner, **params):
                payload = json.loads(params["input"][0]["content"])
                sid = payload["scene"]["scene_id"]
                usage = None if unknown_usage else SimpleNamespace(input_tokens=100000 if expensive else 100, output_tokens=10)
                return SimpleNamespace(model=params["model"], id="offline-fake", status="completed", output=[],
                                       output_text="{" if malformed else mock_content(test.operation, sid), usage=usage)
        def factory(op, limits):
            return OpenAIProvider(budget_workflow_id=op.execution_id, ledger=SpendingLedger(Path(op.spending_ledger_path), limits=limits),
                                  settings=OpenAISettings(model=op.model, max_output_tokens=op.max_output_tokens),
                                  client=Client(), allow_live=True)
        return factory

    def test_shared_live_accounting_and_persistent_call_limit_with_fake_sdk(self):
        operation = self.real_labeled_operation()
        store = SceneStore.create(self.data, operation)
        result = run_scenes(store, self.live_factory(operation))
        self.assertEqual(result["status"], "awaiting_human_review")
        ledger = SpendingLedger(Path(operation.spending_ledger_path), limits=scene_limits(operation))
        self.assertEqual(len(ledger.records()), 6)
        self.assertEqual({row.workflow_id for row in ledger.records()}, {operation.execution_id})
        self.assertTrue(all(row.usage_known for row in ledger.records()))
        with self.assertRaises(BudgetExceededError):
            self.live_factory(operation)(operation, scene_limits(operation)).generate(build_scene_request(SceneRequest(operation=operation, scene_id="scene-01")))

    def test_budget_exhaustion_preserves_completed_scenes(self):
        operation = self.real_labeled_operation()
        store = SceneStore.create(self.data, operation)
        result = run_scenes(store, self.live_factory(operation, expensive=True))
        self.assertEqual(result["status"], "failed")
        self.assertGreater(len(store.selected()), 0)
        self.assertLess(len(store.selected()), 6)
        self.assertEqual(result["scenes"][len(store.selected())]["attempts"][-1]["failure"]["error"], "BudgetExceededError")

    def test_missing_usage_retains_nonzero_reservations(self):
        operation = self.real_labeled_operation()
        store = SceneStore.create(self.data, operation)
        run_scenes(store, self.live_factory(operation, unknown_usage=True), scene_id="scene-01")
        record = SpendingLedger(Path(operation.spending_ledger_path)).records()[0]
        self.assertFalse(record.usage_known)
        self.assertGreater(record.accounted_usd, 0)

    def test_usage_survives_post_response_validation_failure(self):
        operation = self.real_labeled_operation()
        store = SceneStore.create(self.data, operation)
        output = run_scenes(store, self.live_factory(operation, malformed=True))
        failure = output["scenes"][0]["attempts"][0]["failure"]
        self.assertEqual(failure["usage"]["input_tokens"], 100)
        self.assertEqual(failure["validation_rule_codes"], ["schema"])
        self.assertNotIn(PRIVATE, json.dumps(output))

    def test_wrong_provider_budget_scope_is_blocked(self):
        operation = self.real_labeled_operation()
        store = SceneStore.create(self.data, operation)
        result = run_scenes(store, lambda *_: MockAIProvider([]))
        self.assertEqual(result["scenes"][0]["attempts"][0]["failure"]["error"], "ProviderConfigurationError")

    def test_explicit_live_regeneration_uses_same_budget_without_erasing_costs(self):
        operation = self.real_labeled_operation()
        store = SceneStore.create(self.data, operation)
        run_scenes(store, self.live_factory(operation))
        before = SpendingLedger(Path(operation.spending_ledger_path)).records()
        output = run_scenes(store, self.live_factory(operation), scene_id="scene-02", regenerate=True)
        after = SpendingLedger(Path(operation.spending_ledger_path)).records()
        self.assertEqual(len(after), 7)
        self.assertEqual(after[:6], before)
        self.assertEqual({r.workflow_id for r in after}, {operation.execution_id})
        self.assertEqual(output["maximum_attempted_calls"], 7)

    def test_real_response_does_not_erase_upstream_simulated_provenance(self):
        content = mock_content(self.operation, "scene-01")
        class OfflineActual:
            def generate(self, _):
                return GenerationResponse(content=content, provider="offline-actual", model="fake", status="completed", is_simulated=False,
                                          usage=TokenUsage(input_tokens=12, output_tokens=34))
        result = SceneCompositionAgent(OfflineActual()).run(SceneRequest(operation=self.operation, scene_id="scene-01"))
        self.assertFalse(result.provider_is_simulated)
        self.assertTrue(result.is_simulated)
        self.assertTrue(result.input_is_synthetic)
        self.assertFalse(result.usage.is_simulated)

    def test_storage_failure_never_reruns_the_provider(self):
        store = self.store()
        provider = MockAIProvider([mock_content(self.operation, "scene-01")])
        with patch.object(store, "save_scene", side_effect=CompositionStorageError()), self.assertRaises(CompositionStorageError):
            run_scenes(store, lambda *_: provider)
        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(store.inspect()["scenes"][0]["status"], "interrupted")

    def test_unknown_pricing_and_invalid_call_targets_fail_offline(self):
        from studioflow_ai.providers import ProviderConfigurationError
        with self.assertRaises(ProviderConfigurationError):
            plan_scenes(self.operation.model_copy(update={"model": "unknown-model"}))
        for targets in (["scene-99"], ["scene-01", "scene-01"]):
            with self.assertRaises(VisualCompositionInputError):
                plan_scenes(self.operation, targets)

    def test_cli_explicit_live_flag_uses_fake_client_and_saved_operation(self):
        from tests.test_storyboard import FakeAPIClient
        operation = self.real_labeled_operation()
        content = json.loads(mock_content(self.operation, "scene-01"))
        content["object_bindings"] = []  # CLI defaults to no declared recurring objects.
        client = FakeAPIClient(json.dumps(content))
        args = ["--data-dir", str(self.data), "--ledger", operation.spending_ledger_path,
                "scene-generate", "--storyboard-file", "unused.json", "--scene-id", "scene-01", "--provider", "openai", "--live"]
        with patch("scripts.visual_scenes.load_inputs", return_value=operation.request), \
                patch("scripts.visual_scenes.verify_saved_context"), redirect_stdout(StringIO()) as out:
            self.assertEqual(main(args, client_factory=lambda: client), 0)
        output = json.loads(out.getvalue())
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(output["scenes"][0]["status"], "completed")
        self.assertEqual(len(SpendingLedger(Path(operation.spending_ledger_path)).records()), 1)

    def test_cli_invalid_output_bound_and_regeneration_arguments_fail_safely(self):
        for extra in (["--max-output-tokens", "0"], ["--scene-id", "../../bad"]):
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(main(["scene-plan", "--example", "lidar-synthetic", *extra]), 1)
            self.assertNotIn(PRIVATE, out.getvalue())

    def test_tampered_saved_scene_rejected_and_exclusive_lock(self):
        store, _, _ = self.complete()
        file = store.attempts()[0][0] / "result.json"
        data = json.loads(file.read_text())
        data["segment_id"] = str(uuid4())
        file.write_text(json.dumps(data))
        with self.assertRaises(CompositionStorageError):
            SceneStore(store.directory).selected()
        with store.lock(), self.assertRaises(CompositionStorageError):
            with store.lock():
                pass

    def test_interrupted_attempt_requires_deliberate_action(self):
        store = self.store()
        store.start("scene-01", regenerate=False)
        output = run_scenes(store, lambda *_: self.fail("No automatic ambiguous retry"))
        self.assertEqual(output["scenes"][0]["status"], "interrupted")

    def test_assembly_selection_cannot_claim_different_scene_versions(self):
        store, _, output = self.complete()
        selection = Path(output["result_file"]).parent / "selection.json"
        data = json.loads(selection.read_text())
        data["attempt_ids"][0] = str(uuid4())
        selection.write_text(json.dumps(data))
        with self.assertRaises(CompositionStorageError):
            SceneStore(store.directory).inspect()

    def test_unexpected_errors_remain_private_and_diagnosable(self):
        store = self.store()
        def broken(*_):
            raise RuntimeError(PRIVATE)
        with self.assertRaises(VisualCompositionExecutionError) as caught:
            run_scenes(store, broken)
        self.assertEqual(str(caught.exception.debug_exception), PRIVATE)
        self.assertIsNone(caught.exception.__context__)
        self.assertNotIn(PRIVATE, json.dumps(store.inspect()))

    def test_cli_dry_plan_demo_inspect_and_assembly_are_offline(self):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(main(["scene-plan", "--example", "lidar-synthetic"]), 0)
        self.assertEqual(json.loads(out.getvalue())["network_requests"], 0)
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(main(["--data-dir", str(self.data), "scene-demo", "--failure-middle"]), 0)
        demo = json.loads(out.getvalue())
        self.assertEqual(demo["initial_failure"]["status"], "failed")
        self.assertEqual(demo["status"], "awaiting_human_review")
        directory = demo["directory"]
        for command in ("scene-show", "scene-assemble"):
            with redirect_stdout(StringIO()):
                self.assertEqual(main([command, "--execution-dir", directory]), 0)
        with redirect_stdout(StringIO()):
            self.assertEqual(main(["scene-generate", "--execution-dir", directory]), 0)
        with redirect_stdout(StringIO()):
            self.assertEqual(main(["scene-generate", "--execution-dir", directory, "--live", "--provider", "openai"]), 1)


if __name__ == "__main__":
    unittest.main()
