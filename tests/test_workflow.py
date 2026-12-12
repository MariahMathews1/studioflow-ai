"""Deterministic orchestration, partial artifacts, usage, and safe state records."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys
import traceback
import unittest
from unittest.mock import patch
from uuid import uuid4

from pydantic import ValidationError

from studioflow_ai.agents import (
    FactCheckingAgent, FactCheckingInputError, ResearchAgent, ResearchInputError,
    ScriptwritingAgent, ScriptwritingInputError,
)
from studioflow_ai.models import ResearchBrief, VideoProject
from studioflow_ai.providers import (
    AuthenticationError, GenerationResponse, InvalidResponseError, MockAIProvider,
    MockResponsesExhaustedError, ProviderError, ProviderTimeoutError, RateLimitError, TokenUsage,
)
from studioflow_ai.workflows import (
    ContentWorkflow, FailureCode, StageExecution, WorkflowEvent, WorkflowExecutionError,
    WorkflowInputError, WorkflowRequest, WorkflowResult, WorkflowStage, WorkflowStatus,
    WorkflowUsageSummary,
)


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
PRIVATE = "PRIVATE-PROVIDER-DETAILS"


class FakeClock:
    def __init__(self):
        self.seconds = 0.0
        self.wall_offset = 0.0

    def now(self):
        return datetime(2026, 12, 11, tzinfo=timezone.utc) + timedelta(
            seconds=self.seconds + self.wall_offset
        )

    def monotonic(self):
        return self.seconds

    def advance(self, seconds):
        self.seconds += seconds


class OfflineProvider:
    """Configurable origin/usage; no model or network work, even for 'actual' counts."""

    def __init__(self, outcome, name, calls, clock=None, delay=0):
        self.outcome = outcome
        self.name = name
        self.calls = calls
        self.clock = clock
        self.delay = delay
        self.requests = []

    def generate(self, request):
        self.requests.append(request)
        self.calls.append(request.task)
        if self.clock is not None:
            self.clock.advance(self.delay)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class WorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = VideoProject.model_validate_json(
            (FIXTURES / "synthetic_pilot.json").read_text()
        )
        brief = self.project.research_briefs[0]
        self.research = ResearchBrief(
            id=brief.id, project_id=self.project.id,
            summary="SYNTHETIC workflow fixture, never verified research.",
            sources=brief.sources[:1], claims=brief.claims[:1],
        )
        self.script = json.loads((FIXTURES / "synthetic_scriptwriting.json").read_text())
        self.review = json.loads((FIXTURES / "synthetic_factchecking.json").read_text())[
            "complete_review"
        ]
        self.request = WorkflowRequest(
            project_id=self.project.id, topic=self.project.topic, sources=brief.sources,
            content_category="engineering", input_is_synthetic=True,
            script_id=self.script["id"], editorial_angle="A fictional route analogy", tone="Curious",
        )

    def providers(self, outcomes=None):
        outcomes = outcomes or [
            self.research.model_dump_json(), json.dumps(self.script), json.dumps(self.review),
        ]
        return tuple(MockAIProvider([outcome]) for outcome in outcomes)

    def run_workflow(self, outcomes=None, request=None):
        return ContentWorkflow(*self.providers(outcomes)).run(request or self.request)

    def response(self, content, *, simulated=False, usage=None, name="offline-test"):
        return GenerationResponse(
            content=content, provider=name, model=f"{name}-model", request_id=f"{name}-1",
            status="completed", is_simulated=simulated, usage=usage,
        )

    def test_valid_request_and_defaults(self) -> None:
        self.assertEqual(self.request.target_duration_seconds, 75)
        self.assertEqual(self.request.words_per_minute, 150)
        self.assertEqual(self.request.script_revision, 1)
        self.assertEqual(WorkflowRequest.model_validate_json(self.request.model_dump_json()),
                         self.request)
        data = self.request.model_dump()
        del data["script_id"]
        self.assertEqual(WorkflowRequest.model_validate(data).script_id.version, 4)

    def test_invalid_request_fields_and_insufficient_evidence(self) -> None:
        for field, values in {
            "topic": [" "], "project_id": ["invalid"], "sources": [[], self.project.research_briefs[0].sources[1:]],
            "target_audience": [""], "target_duration_seconds": [64, 91, True, "75"],
            "script_revision": [0, True, "1"], "script_id": ["invalid"],
            "words_per_minute": [0, -1, float("inf")], "editorial_angle": [" "], "tone": [" "],
            "content_category": ["unsupported"], "input_is_synthetic": ["true"],
        }.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ValidationError):
                    WorkflowRequest.model_validate({**self.request.model_dump(), field: value})

    def test_invalid_input_stops_before_any_provider_call(self) -> None:
        providers = self.providers()
        workflow = ContentWorkflow(*providers)
        for invalid in (None, self.request.model_copy(update={"sources": ()}),
                        self.request.model_copy(update={"script_revision": 0})):
            with self.assertRaises(WorkflowInputError) as caught:
                workflow.run(invalid)
            self.assertIsNone(caught.exception.__context__)
        self.assertTrue(all(not provider.requests for provider in providers))

    def test_successful_three_agent_workflow(self) -> None:
        result = self.run_workflow()
        self.assertEqual(result.status, WorkflowStatus.AWAITING_HUMAN_REVIEW)
        self.assertEqual(result.next_action, "human_review")
        self.assertEqual([stage.status for stage in result.stages], ["succeeded"] * 3)
        self.assertEqual(result.project_id, self.project.id)
        self.assertIsNotNone(result.research)
        self.assertIsNotNone(result.scriptwriting)
        self.assertIsNotNone(result.factchecking)
        self.assertIsNone(result.failure)

    def test_real_call_order_with_separate_injected_providers(self) -> None:
        calls = []
        providers = [OfflineProvider(self.response(content, name=name), name, calls)
                     for content, name in zip(
                         [self.research.model_dump_json(), json.dumps(self.script), json.dumps(self.review)],
                         ["research-provider", "script-provider", "review-provider"],
                     )]
        result = ContentWorkflow(*providers).run(self.request)
        self.assertEqual(calls, ["research", "scriptwriting", "fact_checking"])
        self.assertEqual([stage.provider for stage in result.stages],
                         ["research-provider", "script-provider", "review-provider"])
        self.assertTrue(all(len(provider.requests) == 1 for provider in providers))

    def test_actual_objects_are_passed_between_workers_without_rebuilding(self) -> None:
        outputs = {}
        real_research = ResearchAgent.run
        real_script = ScriptwritingAgent.run
        real_review = FactCheckingAgent.run

        def research(agent, request):
            outputs["research"] = real_research(agent, request)
            return outputs["research"]

        def script(agent, request):
            self.assertIs(request.research, outputs["research"])
            outputs["script"] = real_script(agent, request)
            return outputs["script"]

        def review(agent, request):
            self.assertIs(request.scriptwriting, outputs["script"])
            self.assertIs(request.research, outputs["research"])
            outputs["review"] = real_review(agent, request)
            return outputs["review"]

        with patch.object(ResearchAgent, "run", research), patch.object(ScriptwritingAgent, "run", script), \
                patch.object(FactCheckingAgent, "run", review):
            result = self.run_workflow()
        self.assertIs(result.latest_artifact, outputs["review"])
        self.assertEqual(result.research, outputs["research"])
        self.assertEqual(result.scriptwriting, outputs["script"])

    def test_complete_context_propagates_to_generation_requests(self) -> None:
        request = WorkflowRequest.model_validate({
            **self.request.model_dump(), "research_focus": ["Motion instructions"],
            "target_audience": "Curious students", "target_duration_seconds": 80,
            "words_per_minute": 120,
        })
        script = {**self.script, "target_duration_seconds": 80}
        providers = self.providers([self.research.model_dump_json(), json.dumps(script), json.dumps(self.review)])
        ContentWorkflow(*providers).run(request)
        research = json.loads(providers[0].requests[0].user_prompt)["task"]
        writing = json.loads(providers[1].requests[0].user_prompt)["task"]
        self.assertEqual(research["content_category"], "engineering")
        self.assertEqual(research["research_focus"], ["Motion instructions"])
        for task in (research, writing):
            self.assertEqual(task["topic"], request.topic)
            self.assertEqual(task["target_audience"], "Curious students")
            self.assertEqual(task["target_duration_seconds"], 80)
        self.assertEqual(writing["words_per_minute"], 120)
        self.assertEqual(writing["editorial_angle"], request.editorial_angle)
        self.assertEqual(writing["tone"], request.tone)

    def test_exact_script_revision_and_project_relationships(self) -> None:
        script = {**self.script, "revision": 2}
        review = deepcopy(self.review)
        review["research_report"]["script_revision"] = 2
        request = WorkflowRequest.model_validate({**self.request.model_dump(), "script_revision": 2})
        result = self.run_workflow(
            [self.research.model_dump_json(), json.dumps(script), json.dumps(review)], request
        )
        self.assertEqual(result.scriptwriting.script.revision, 2)
        self.assertEqual(result.factchecking.request.script_revision, 2)
        self.assertEqual(result.scriptwriting.script.research_brief_id, result.research.brief.id)

    def test_wrong_script_revision_fails_instead_of_producing_editorial_success(self) -> None:
        script = {**self.script, "revision": 2}
        result = self.run_workflow([self.research.model_dump_json(), json.dumps(script), json.dumps(self.review)])
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.stages[1].failure.code, "invalid_response")
        self.assertIsNotNone(result.research)
        self.assertIsNone(result.scriptwriting)

    def test_revision_required_is_not_an_operational_failure(self) -> None:
        review = deepcopy(self.review)
        review["segment_reviews"][1]["findings"][0].update(
            status="unsupported", recommended_correction="SYNTHETIC correction: qualify this statement."
        )
        result = self.run_workflow([self.research.model_dump_json(), json.dumps(self.script), json.dumps(review)])
        self.assertEqual(result.status, "revision_required")
        self.assertEqual(result.next_action, "address_findings")
        self.assertIsNone(result.failure)
        self.assertEqual([stage.status for stage in result.stages], ["succeeded"] * 3)
        self.assertIn("qualify", result.factchecking.report.segment_reviews[1].findings[0].recommended_correction)

    def test_incomplete_review_is_preserved(self) -> None:
        review = {**self.review, "segment_reviews": self.review["segment_reviews"][1:]}
        result = self.run_workflow([self.research.model_dump_json(), json.dumps(self.script), json.dumps(review)])
        self.assertEqual(result.status, "review_incomplete")
        self.assertEqual(result.next_action, "complete_review")
        self.assertFalse(result.factchecking.review_complete)
        self.assertIsNone(result.failure)

    def test_duration_warnings_remain_separate_from_factual_outcome(self) -> None:
        result = self.run_workflow()
        self.assertEqual(result.status, "awaiting_human_review")
        self.assertEqual(len(result.scriptwriting.duration_warnings), 3)
        self.assertFalse(result.factchecking.has_blocking_findings)
        self.assertEqual(result.scriptwriting.script.segments[0].narration_text,
                         self.script["segments"][0]["narration_text"])

    def test_failure_at_every_stage_preserves_prefix_and_skips_downstream(self) -> None:
        for index in range(3):
            outcomes = [self.research.model_dump_json(), json.dumps(self.script), json.dumps(self.review)]
            outcomes[index] = ProviderTimeoutError()
            providers = self.providers(outcomes)
            result = ContentWorkflow(*providers).run(self.request)
            with self.subTest(index=index):
                self.assertEqual(result.status, "failed")
                self.assertEqual(result.next_action, "inspect_failure")
                self.assertEqual([stage.status for stage in result.stages],
                                 ["succeeded"] * index + ["failed"] + ["skipped"] * (2 - index))
                self.assertEqual(result.research is not None, index >= 1)
                self.assertEqual(result.scriptwriting is not None, index >= 2)
                self.assertIsNone(result.factchecking)
                self.assertEqual([len(provider.requests) for provider in providers],
                                 [1] * (index + 1) + [0] * (2 - index))

    def test_safe_expected_provider_error_classification_without_retries(self) -> None:
        for error, code, retryable in (
            (AuthenticationError(), FailureCode.AUTHENTICATION, False),
            (RateLimitError(), FailureCode.RATE_LIMIT, True),
            (ProviderTimeoutError(), FailureCode.TIMEOUT, True),
            (InvalidResponseError(), FailureCode.INVALID_RESPONSE, False),
            (MockResponsesExhaustedError(), FailureCode.MOCK_EXHAUSTED, False),
            (ProviderError(), FailureCode.PROVIDER, False),
        ):
            providers = self.providers([error, json.dumps(self.script), json.dumps(self.review)])
            result = ContentWorkflow(*providers).run(self.request)
            self.assertEqual(result.failure.code, code)
            self.assertEqual(result.failure.retryable, retryable)
            self.assertEqual(len(providers[0].requests), 1)

    def test_expected_agent_input_errors_are_safe_stage_failures(self) -> None:
        for agent, error_type, index in (
            (ResearchAgent, ResearchInputError, 0),
            (ScriptwritingAgent, ScriptwritingInputError, 1),
            (FactCheckingAgent, FactCheckingInputError, 2),
        ):
            with patch.object(agent, "run", side_effect=error_type()):
                result = self.run_workflow()
            self.assertEqual(result.stages[index].failure.code, "agent_input_error")
            self.assertEqual(result.status, "failed")

    def test_failed_validation_after_response_keeps_usage_and_metadata(self) -> None:
        invalid = self.response("{" + PRIVATE, simulated=True,
                                usage=TokenUsage(input_tokens=9, output_tokens=4, is_simulated=True))
        providers = self.providers([self.research.model_dump_json(), invalid, json.dumps(self.review)])
        result = ContentWorkflow(*providers).run(self.request)
        failed = result.stages[1]
        self.assertEqual(failed.failure.code, "invalid_response")
        self.assertEqual(failed.provider, "mock")
        self.assertEqual(failed.request_id, "offline-test-1")
        self.assertEqual(failed.usage.input_tokens, 9)
        self.assertEqual(failed.response_status, "completed")
        self.assertEqual(result.usage.simulated_known_output_tokens, 4)
        self.assertNotIn(PRIVATE, result.model_dump_json())
        self.assertIsNotNone(result.research)

    def test_raw_provider_error_text_and_context_are_never_copied(self) -> None:
        class PrivateProviderFailure(ProviderError):
            message = PRIVATE

        result = self.run_workflow([PrivateProviderFailure(), json.dumps(self.script), json.dumps(self.review)])
        self.assertEqual(result.failure.code, "provider_error")
        self.assertNotIn(PRIVATE, result.model_dump_json())
        self.assertTrue(all(PRIVATE not in event.message for event in result.events))

    def test_unexpected_bug_preserves_partial_result_and_private_debug_access(self) -> None:
        original = RuntimeError(PRIVATE)
        providers = list(self.providers())
        providers[1] = OfflineProvider(original, "script", [])
        with self.assertRaises(WorkflowExecutionError) as caught:
            ContentWorkflow(*providers).run(self.request)
        error = caught.exception
        self.assertEqual(error.result.status, "failed")
        self.assertEqual(error.result.failure.code, "unexpected_error")
        self.assertIsNotNone(error.result.research)
        self.assertIsNone(error.result.scriptwriting)
        self.assertIs(error.debug_exception, original)
        self.assertNotIn(PRIVATE, "".join(traceback.format_exception(error)))
        self.assertNotIn(PRIVATE, error.result.model_dump_json())
        self.assertIsNone(error.__context__)
        self.assertIsNone(error.__cause__)

    def test_wrong_worker_output_is_a_programming_error_not_an_editorial_result(self) -> None:
        providers = self.providers()
        with patch.object(ResearchAgent, "run", return_value=object()):
            with self.assertRaises(WorkflowExecutionError) as caught:
                ContentWorkflow(*providers).run(self.request)
        self.assertEqual(caught.exception.result.failure.code, "unexpected_error")
        self.assertEqual(caught.exception.result.stages[1].status, "skipped")

    def test_workflow_status_transition_trace(self) -> None:
        result = self.run_workflow()
        trace = [event.status for event in result.events]
        self.assertEqual(trace, [
            "pending", "researching", "researching", "scriptwriting", "scriptwriting",
            "fact_checking", "fact_checking", "awaiting_human_review", "awaiting_human_review",
        ])

    def test_failure_event_order_and_safe_messages(self) -> None:
        result = self.run_workflow([
            self.research.model_dump_json(), ProviderTimeoutError(), json.dumps(self.review)
        ])
        self.assertEqual([event.kind for event in result.events], [
            "workflow_started", "stage_started", "stage_completed", "stage_started",
            "stage_failed", "stage_skipped", "workflow_terminated",
        ])
        self.assertEqual([event.sequence for event in result.events], list(range(1, 8)))
        self.assertEqual(result.events[-1].status, "failed")
        self.assertTrue(all(self.project.topic not in event.message for event in result.events))

    def test_monotonic_timing_and_utc_timestamps(self) -> None:
        clock = FakeClock()
        calls = []
        providers = [OfflineProvider(self.response(content), str(index), calls, clock, index)
                     for index, content in enumerate(
                         [self.research.model_dump_json(), json.dumps(self.script), json.dumps(self.review)], 1
                     )]
        result = ContentWorkflow(*providers, clock=clock).run(self.request)
        self.assertEqual([stage.elapsed_seconds for stage in result.stages], [1, 2, 3])
        self.assertEqual(result.elapsed_seconds, 6)
        self.assertEqual((result.completed_at - result.started_at).total_seconds(), 6)
        self.assertTrue(all(event.timestamp.tzinfo is not None for event in result.events))

    def test_failed_stage_has_elapsed_time_and_skipped_stage_does_not(self) -> None:
        clock = FakeClock()
        calls = []
        providers = [
            OfflineProvider(self.response(self.research.model_dump_json()), "r", calls, clock, 2),
            OfflineProvider(ProviderTimeoutError(), "s", calls, clock, 5),
            OfflineProvider(self.response(json.dumps(self.review)), "f", calls, clock, 7),
        ]
        result = ContentWorkflow(*providers, clock=clock).run(self.request)
        self.assertEqual(result.elapsed_seconds, 7)
        self.assertEqual(result.stages[1].elapsed_seconds, 5)
        self.assertIsNone(result.stages[2].elapsed_seconds)
        self.assertIsNone(result.stages[2].started_at)

    def test_actual_simulated_and_unknown_usage_are_separate(self) -> None:
        calls = []
        providers = [
            OfflineProvider(self.response(self.research.model_dump_json(), simulated=True,
                usage=TokenUsage(input_tokens=10, output_tokens=5, is_simulated=True)), "r", calls),
            OfflineProvider(self.response(json.dumps(self.script),
                usage=TokenUsage(input_tokens=20)), "s", calls),
            OfflineProvider(self.response(json.dumps(self.review)), "f", calls),
        ]
        result = ContentWorkflow(*providers).run(self.request)
        usage = result.usage
        self.assertEqual(usage.simulated_known_input_tokens, 10)
        self.assertEqual(usage.simulated_known_output_tokens, 5)
        self.assertEqual(usage.actual_known_input_tokens, 20)
        self.assertEqual(usage.actual_known_output_tokens, 0)
        self.assertEqual(usage.unknown_input_stages, (WorkflowStage.FACT_CHECKING,))
        self.assertEqual(usage.unknown_output_stages,
                         (WorkflowStage.SCRIPTWRITING, WorkflowStage.FACT_CHECKING))
        self.assertEqual(usage.unknown_origin_stages, ())
        self.assertNotIn("total_tokens", usage.model_dump())
        self.assertTrue(result.is_simulated)
        self.assertFalse(result.stages[1].provider_is_simulated)
        self.assertTrue(result.scriptwriting.is_simulated)

    def test_unknown_usage_is_not_zero_and_skipped_stages_are_excluded(self) -> None:
        result = self.run_workflow([
            self.research.model_dump_json(), ProviderTimeoutError(), json.dumps(self.review)
        ])
        self.assertEqual(result.usage.unknown_input_stages,
                         (WorkflowStage.RESEARCH, WorkflowStage.SCRIPTWRITING))
        self.assertEqual(result.usage.unknown_origin_stages, (WorkflowStage.SCRIPTWRITING,))
        self.assertNotIn(WorkflowStage.FACT_CHECKING, result.usage.unknown_output_stages)

    def test_zero_reported_usage_is_known(self) -> None:
        outcomes = [self.response(content, simulated=True,
                                 usage=TokenUsage(input_tokens=0, output_tokens=0, is_simulated=True))
                    for content in [self.research.model_dump_json(), json.dumps(self.script), json.dumps(self.review)]]
        result = self.run_workflow(outcomes)
        self.assertEqual(result.usage.unknown_input_stages, ())
        self.assertEqual(result.usage.unknown_output_stages, ())
        self.assertEqual(result.usage.simulated_known_input_tokens, 0)

    def test_unknown_response_origin_remains_explicit_after_research_failure(self) -> None:
        result = self.run_workflow([ProviderTimeoutError(), json.dumps(self.script), json.dumps(self.review)])
        self.assertIsNone(result.is_simulated)
        self.assertEqual(result.usage.unknown_origin_stages, (WorkflowStage.RESEARCH,))
        self.assertTrue(result.input_is_synthetic)
        self.assertIn("UNSUITABLE FOR PUBLICATION", result.notice)

    def test_human_approval_and_publication_are_never_granted(self) -> None:
        result = self.run_workflow()
        self.assertEqual(result.human_approval, "not_approved")
        self.assertEqual(result.publication_status, "not_authorized")
        for change in ({"human_approval": "approved"}, {"publication_status": "authorized"}):
            with self.assertRaises(ValidationError):
                WorkflowResult.model_validate({**result.model_dump(), **change})

    def test_json_has_one_artifact_tree_with_access_to_all_completed_work(self) -> None:
        result = self.run_workflow()
        data = json.loads(result.model_dump_json())
        self.assertIn("latest_artifact", data)
        self.assertNotIn("research", data)
        self.assertNotIn("scriptwriting", data)
        self.assertNotIn("factchecking", data)
        restored = WorkflowResult.model_validate(data)
        self.assertEqual(restored, result)
        self.assertEqual(restored.research, result.research)
        self.assertEqual(restored.scriptwriting, result.scriptwriting)

    def test_partial_results_json_round_trip(self) -> None:
        for index in range(3):
            outcomes = [self.research.model_dump_json(), json.dumps(self.script), json.dumps(self.review)]
            outcomes[index] = ProviderTimeoutError()
            result = self.run_workflow(outcomes)
            self.assertEqual(WorkflowResult.model_validate_json(result.model_dump_json()), result)

    def test_lifecycle_and_usage_cannot_claim_false_success_on_round_trip(self) -> None:
        result = self.run_workflow()
        for change in ({"status": "failed"}, {"status": "pending"}, {"latest_artifact": None},
                       {"usage": WorkflowUsageSummary()}, {"is_simulated": False},
                       {"events": result.events[:-1]}, {"next_action": "inspect_failure"}):
            with self.subTest(change=tuple(change)), self.assertRaises(ValidationError):
                WorkflowResult.model_validate({**result.model_dump(), **change})
        data = result.model_dump(mode="json")
        data["stages"][0]["artifact_id"] = str(uuid4())
        with self.assertRaises(ValidationError):
            WorkflowResult.model_validate(data)

    def test_skipped_stage_contract_cannot_invent_usage_or_execution(self) -> None:
        with self.assertRaises(ValidationError):
            StageExecution(stage="research", status="skipped", usage=TokenUsage(input_tokens=1))
        with self.assertRaises(ValidationError):
            StageExecution(stage="research", status="succeeded")
        with self.assertRaises(ValidationError):
            StageExecution(stage="research", status="failed")

    def test_events_reject_sensitive_free_text_messages(self) -> None:
        with self.assertRaises(ValidationError):
            WorkflowEvent(sequence=1, kind="workflow_started", timestamp=FakeClock().now(),
                          status="pending", message=PRIVATE)

    def test_repeated_runs_do_not_share_execution_state_or_resume(self) -> None:
        outcomes = [self.research.model_dump_json(), json.dumps(self.script), json.dumps(self.review)]
        providers = tuple(MockAIProvider([outcome, outcome]) for outcome in outcomes)
        workflow = ContentWorkflow(*providers)
        first = workflow.run(self.request)
        second = workflow.run(self.request)
        self.assertNotEqual(first.workflow_id, second.workflow_id)
        self.assertEqual(len(first.events), len(second.events))
        self.assertEqual([len(provider.requests) for provider in providers], [2, 2, 2])

    def test_all_demos_and_workflow_are_offline(self) -> None:
        code = '''
import contextlib, io, json, runpy, socket, sys
from unittest.mock import patch
with patch.object(socket, "socket", side_effect=AssertionError("Network forbidden")), \\
     patch.object(socket, "create_connection", side_effect=AssertionError("Network forbidden")), \\
     patch.object(socket, "getaddrinfo", side_effect=AssertionError("DNS forbidden")):
    modules = ("scripts.demo_research", "scripts.demo_scriptwriting", "scripts.demo_factchecking")
    for module in modules:
        with contextlib.redirect_stdout(io.StringIO()):
            runpy.run_module(module, run_name="__main__")
    sys.argv = ["demo_workflow", "--json"]
    runpy.run_module("scripts.demo_workflow", run_name="__main__")
'''
        run = subprocess.run([sys.executable, "-W", "error", "-c", code], cwd=ROOT,
                             capture_output=True, text=True, check=False, timeout=20)
        self.assertEqual(run.returncode, 0, run.stderr)
        data = json.loads(run.stdout)
        self.assertEqual([item["result"]["status"] for item in data["scenarios"]],
                         ["awaiting_human_review", "revision_required", "failed", "review_incomplete"])
        for item in data["scenarios"]:
            result = WorkflowResult.model_validate(item["result"])
            self.assertTrue(result.is_simulated)
            self.assertTrue(result.input_is_synthetic)


if __name__ == "__main__":
    unittest.main()
