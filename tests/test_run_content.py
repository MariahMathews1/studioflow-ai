"""Production command tests: every execution uses injected offline API clients."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from decimal import Decimal
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
import openai as sdk

from scripts.run_content import main
from studioflow_ai.agents import ResearchResult
from studioflow_ai.models import ResearchBrief, ResearchClaim, Source
from studioflow_ai.production import SourceInput, SourceInputError, load_source_input, prepare_request
from studioflow_ai.providers import BudgetLimits, SpendingLedger, TERRA_PRICING, TokenUsage
from studioflow_ai.storage import StorageError, WorkspaceRepository


ROOT = Path(__file__).resolve().parents[1]
REAL_INPUT = ROOT / "inputs/sources/printer_fdm_fff.json"
PRIVATE = "PRIVATE-ERROR-NOT-FOR-OUTPUT"


class FakeProductionClient:
    """Build fictional responses from actual requests; never perform research/HTTP."""

    def __init__(self, stage, *, failure=None, verdict="supported", usage=True, incomplete=False):
        self.stage = stage
        self.failure = failure
        self.verdict = verdict
        self.usage = usage
        self.incomplete = incomplete
        self.calls = []
        self.options = []
        self.responses = self

    def with_options(self, **options):
        self.options.append(options)
        return self

    def create(self, **params):
        self.calls.append(deepcopy(params))
        if self.failure is not None:
            raise self.failure
        payload = json.loads(params["input"][0]["content"])
        task = payload.get("task", payload)
        if self.stage == "research":
            evidence = {item["source_id"]: item["excerpts"] for item in payload["supplied_evidence"]}
            sources = tuple(Source.model_validate({**item, "excerpts": evidence[item["id"]]})
                            for item in payload["source_records"])
            brief = ResearchBrief(
                project_id=task["project_id"], summary="OFFLINE UNIT TEST ONLY; no real agent reasoning.",
                sources=sources, claims=(ResearchClaim(statement="OFFLINE UNIT TEST ASSERTION ONLY.",
                                                       source_ids=(sources[0].id,)),),
            )
            content = brief.model_dump_json()
        elif self.stage == "scriptwriting":
            research = ResearchResult.model_validate(payload["research"])
            content = json.dumps({
                "id": task["script_id"], "project_id": task["project_id"], "revision": task["revision"],
                "research_brief_id": str(research.brief.id), "target_duration_seconds": task["target_duration_seconds"],
                "title": "OFFLINE UNIT TEST SCRIPT; NOT PRODUCTION CONTENT",
                "segments": [
                    {"id": str(uuid4()), "sequence_order": 1, "narration_text": "OFFLINE TEST: could this be a route?",
                     "estimated_duration_seconds": 5},
                    {"id": str(uuid4()), "sequence_order": 2, "narration_text": research.brief.claims[0].statement,
                     "estimated_duration_seconds": 65, "claim_ids": [str(research.brief.claims[0].id)]},
                ],
            })
        else:
            # FactCheckingAgent puts complete artifacts into its task JSON.
            research = ResearchResult.model_validate(payload["research"])
            script = payload["scriptwriting"]["script"]
            claim = research.brief.claims[0]
            source_ids = [str(source_id) for source_id in claim.source_ids]
            content = json.dumps({
                "research_report": {
                    "project_id": task["project_id"], "script_id": task["script_id"],
                    "script_revision": task["script_revision"],
                    "status": "supported" if self.verdict == "supported" else "needs_revision",
                    "findings": [{"claim_id": str(claim.id), "status": self.verdict,
                                  "rationale": "OFFLINE TEST VERDICT; no genuine verification.",
                                  "source_ids": source_ids,
                                  "recommended_correction": "OFFLINE TEST: inspect the assertion."}],
                },
                "segment_reviews": [
                    {"segment_id": script["segments"][0]["id"], "status": "no_factual_assertions",
                     "rationale": "OFFLINE TEST question."},
                    {"segment_id": script["segments"][1]["id"], "status": "reviewed",
                     "rationale": "OFFLINE TEST review.", "findings": [{
                         "assertion": script["segments"][1]["narration_text"], "status": self.verdict,
                         "rationale": "OFFLINE TEST; no genuine factual review.",
                         "claim_ids": [str(claim.id)], "source_ids": source_ids,
                     }]},
                ],
            })
        if self.stage == "fact_checking" and self.incomplete:
            partial = json.loads(content)
            partial["segment_reviews"] = partial["segment_reviews"][1:]
            content = json.dumps(partial)
        return SimpleNamespace(
            id=f"resp_offline_{self.stage}", model=params["model"], status="completed", output=[],
            output_text=content,
            usage=SimpleNamespace(input_tokens=100, output_tokens=50) if self.usage else None,
        )


class RunContentTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.workspace = self.directory / "workspace.sqlite3"
        self.ledger = self.directory / "spending.sqlite3"
        self.project_id = uuid4()
        self.addCleanup(patch.stopall)
        patch("socket.create_connection", side_effect=AssertionError("Network forbidden")).start()
        patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")).start()
        patch("studioflow_ai.providers.openai.sdk.OpenAI", side_effect=AssertionError("Real client forbidden")).start()
        # Never inspect an existing key. Permit harmless argparse locale reads.
        def no_key(name, default=None):
            if name == "OPENAI_API_KEY":
                raise AssertionError("Credential access forbidden")
            return default
        patch("studioflow_ai.providers.openai.os.environ.get", side_effect=no_key).start()

    def args(self):
        return ["--sources", str(REAL_INPUT), "--workspace", str(self.workspace),
                "--ledger", str(self.ledger), "--project-id", str(self.project_id)]

    def invoke(self, extra=(), *, clients=None, args=None):
        output = StringIO()
        with redirect_stdout(output):
            status = main([*(args if args is not None else self.args()), *extra],
                          client_factory=(lambda stage: clients[stage]) if clients else None)
        return status, json.loads(output.getvalue())

    def clients(self, **kwargs):
        return {stage: FakeProductionClient(stage, **kwargs)
                for stage in ("research", "scriptwriting", "fact_checking")}

    def write_input(self, data):
        path = self.directory / "source-input.json"
        path.write_text(json.dumps(data))
        return path

    def test_prepared_real_source_input_uses_existing_source_contracts(self):
        bundle = load_source_input(REAL_INPUT)
        self.assertFalse(bundle.input_is_synthetic)
        self.assertEqual(bundle.excerpt_kind, "verbatim_quotations")
        self.assertEqual(len(bundle.sources), 4)
        self.assertTrue(all(isinstance(source, Source) and source.excerpts for source in bundle.sources))
        self.assertEqual({source.retrieval_date.isoformat() for source in bundle.sources}, {"2026-12-12"})
        self.assertTrue(all("PARAPHRASED NOTES" in source.notes for source in bundle.sources))
        self.assertEqual(SourceInput.model_validate_json(bundle.model_dump_json()), bundle)

    def test_loader_rejects_metadata_without_evidence(self):
        data = json.loads(REAL_INPUT.read_text())
        data["sources"][0]["excerpts"] = []
        with self.assertRaises(SourceInputError) as caught:
            load_source_input(self.write_input(data))
        self.assertIsNone(caught.exception.__context__)

    def test_loader_rejects_missing_or_empty_source_records(self):
        for data in ({"input_is_synthetic": False, "excerpt_kind": "verbatim_quotations", "sources": []}, {}):
            with self.subTest(data=data), self.assertRaises(SourceInputError):
                load_source_input(self.write_input(data))

    def test_loader_requires_explicit_strict_provenance_and_excerpt_type(self):
        data = json.loads(REAL_INPUT.read_text())
        for changes in ({"input_is_synthetic": "false"}, {"excerpt_kind": "paraphrases"}):
            with self.subTest(changes=changes), self.assertRaises(SourceInputError):
                load_source_input(self.write_input({**data, **changes}))
        del data["input_is_synthetic"]
        with self.assertRaises(SourceInputError):
            load_source_input(self.write_input(data))

    def test_loader_rejects_duplicate_source_identifiers(self):
        data = json.loads(REAL_INPUT.read_text())
        data["sources"][1]["id"] = data["sources"][0]["id"]
        with self.assertRaises(SourceInputError):
            load_source_input(self.write_input(data))

    def test_loader_rejects_old_synthetic_fixture_shape(self):
        with self.assertRaises(SourceInputError):
            load_source_input(ROOT / "tests/fixtures/synthetic_pilot.json")

    def test_unreadable_or_malformed_input_does_not_expose_content(self):
        path = self.directory / "bad.json"
        path.write_text(PRIVATE)
        for source in (path, self.directory / "missing.json"):
            with self.subTest(source=source), self.assertRaises(SourceInputError) as caught:
                load_source_input(source)
            self.assertNotIn(PRIVATE, str(caught.exception))
            self.assertIsNone(caught.exception.__context__)

    def test_default_and_explicit_dry_run_make_no_api_or_storage_calls(self):
        for flags in ([], ["--dry-run"], ["--provider", "openai"]):
            with self.subTest(flags=flags), patch("scripts.run_content.SpendingLedger", side_effect=AssertionError("No ledger writes")), \
                    patch("scripts.run_content.WorkspaceRepository", side_effect=AssertionError("No workspace writes")):
                status, output = self.invoke(flags)
            self.assertEqual(status, 0)
            self.assertEqual(output["mode"], "dry_run")
            self.assertEqual(output["network_requests"], 0)
            self.assertFalse(output["credentials_read"])
            self.assertFalse(output["storage_writes"])
            self.assertEqual(output["model"], "gpt-6.1-terra")
            self.assertEqual(len(output["available_sources"]), 4)
        self.assertFalse(self.workspace.exists())
        self.assertFalse(self.ledger.exists())

    def test_dry_run_reports_plan_limits_and_uncertain_downstream_sizes(self):
        _, output = self.invoke()
        self.assertEqual(output["budget"], {"monthly_usd": "5.00", "workflow_usd": "0.50", "max_calls_per_workflow": 3})
        self.assertEqual([stage["stage"] for stage in output["planned_stages"]],
                         ["research", "scriptwriting", "fact_checking"])
        self.assertTrue(all(stage["max_output_tokens"] == 8192 for stage in output["planned_stages"]))
        self.assertIn("depend on earlier outputs", output["cost_notice"])

    def test_synthetic_input_stays_labeled_in_dry_run_and_is_blocked_live(self):
        data = json.loads(REAL_INPUT.read_text())
        data["input_is_synthetic"] = True
        args = self.args()
        args[1] = str(self.write_input(data))
        status, output = self.invoke(args=args)
        self.assertEqual(status, 0)
        self.assertTrue(output["input_is_synthetic"])
        self.assertIn("UNSUITABLE FOR PUBLICATION", output["notice"])
        status, _ = self.invoke(["--provider", "openai", "--live"], args=args)
        self.assertEqual(status, 1)
        self.assertFalse(self.workspace.exists())
        self.assertFalse(self.ledger.exists())

    def test_pilot_editorial_preferences_are_task_data_not_fixed_narration(self):
        request = prepare_request(load_source_input(REAL_INPUT))
        for text in ("compelling question", "slicing", "G-code", "firmware", "motor control", "tracing a square",
                     "170–185", "150 WPM", "takeaway", "not claim that all printers"):
            self.assertIn(text, request.editorial_angle)
        self.assertEqual(request.target_duration_seconds, 75)
        self.assertEqual(request.words_per_minute, 150)
        self.assertTrue(request.research_focus)

    def test_other_topics_and_editorial_angle_are_supported(self):
        status, output = self.invoke(["--topic", "How does a battery store energy?", "--category", "science",
                                     "--audience", "Curious students", "--duration", "90",
                                     "--editorial-angle", "Focus on a useful analogy"])
        self.assertEqual(status, 0)
        self.assertNotIn("FDM/FFF", output["editorial_angle"])
        self.assertIn("Focus on a useful analogy", output["editorial_angle"])
        self.assertEqual(output["target_duration_seconds"], 90)

    def test_live_requires_explicit_provider_selection(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as caught:
            main([*self.args(), "--live"])
        self.assertEqual(caught.exception.code, 2)
        self.assertFalse(self.ledger.exists())

    def test_invalid_argument_values_fail_before_execution(self):
        for flags in (["--duration", "64"], ["--duration", "91"], ["--duration", "nan"],
                      ["--topic", " "], ["--audience", " "], ["--editorial-angle", " "],
                      ["--model", "unknown-model"], ["--ledger", str(self.workspace)]):
            with self.subTest(flags=flags):
                status, output = self.invoke(flags)
                self.assertEqual(status, 1)
                self.assertIn("error", output)
        self.assertFalse(self.ledger.exists())
        self.assertFalse(self.workspace.exists())

    def test_argparse_rejects_missing_source_invalid_category_provider_and_uuid(self):
        for args in ([], [*self.args(), "--category", "sports"], [*self.args(), "--provider", "mock"],
                     [*self.args(), "--project-id", "bad"], [*self.args(), "--live", "--dry-run"]):
            with self.subTest(args=args), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                main(args)

    def test_successful_fake_live_pipeline_persists_and_exports_actual_handoffs(self):
        clients = self.clients()
        status, output = self.invoke(["--provider", "openai", "--live", "--export"], clients=clients)
        self.assertEqual(status, 0, output)
        self.assertEqual(output["status"], "awaiting_human_review")
        self.assertTrue(output["saved"])
        self.assertEqual(output["research_claim_count"], 1)
        self.assertIsNotNone(output["narration_word_count"])
        self.assertIsNotNone(output["estimated_narration_duration_seconds"])
        self.assertTrue(output["duration_warnings"])
        self.assertEqual(output["human_approval"], "not_approved")
        self.assertEqual(output["publication_status"], "not_authorized")
        self.assertEqual(output["blocking_findings"], [])
        with WorkspaceRepository(self.workspace, create=False) as repository:
            saved = repository.load_run(UUID(output["workflow_id"]))
            self.assertEqual(saved.result.scriptwriting.research, saved.result.research)
            self.assertEqual(saved.result.research.brief.sources, load_source_input(REAL_INPUT).sources)
            self.assertEqual(saved.result.factchecking.request.scriptwriting, saved.result.scriptwriting)
        self.assertEqual({path.name for path in Path(output["export_directory"]).iterdir()},
                         {"research.json", "script.json", "fact_check.json", "workflow.json", "summary.json"})
        self.assertTrue(Path(output["narration_path"]).is_file())
        self.assertTrue(all(len(client.calls) == 1 for client in clients.values()))

    def test_all_agents_share_budget_id_limits_and_report_only_their_cost(self):
        ledger = SpendingLedger(self.ledger)
        old_id = ledger.reserve(uuid4(), TERRA_PRICING, input_tokens=100, max_output_tokens=100)
        ledger.settle(old_id, TokenUsage(input_tokens=100, output_tokens=100))
        old = ledger.records()[0]
        status, output = self.invoke(["--provider", "openai", "--live"], clients=self.clients())
        self.assertEqual(status, 0)
        records = SpendingLedger(self.ledger).records()
        self.assertEqual(records[0], old)
        self.assertEqual({str(row.workflow_id) for row in records[1:]}, {output["spending"]["budget_workflow_id"]})
        self.assertEqual(len(records), 4)
        self.assertEqual(Decimal(output["local_spending"]["accounted_usd"]), Decimal("0.00105"))
        self.assertEqual(SpendingLedger(self.ledger).limits, BudgetLimits())

    def test_request_parameters_and_editorial_input_reach_existing_agents(self):
        clients = self.clients()
        status, _ = self.invoke(["--provider", "openai", "--live"], clients=clients)
        self.assertEqual(status, 0)
        for client in clients.values():
            params = client.calls[0]
            self.assertEqual(params["max_output_tokens"], 8192)
            self.assertIs(params["store"], False)
            self.assertEqual(params["tools"], [])
            self.assertEqual(client.options, [{"max_retries": 0, "timeout": 60}])
        writing = clients["scriptwriting"].calls[0]
        self.assertIn("170–185", json.loads(writing["input"][0]["content"])["task"]["editorial_angle"])
        self.assertNotIn("tracing a square", writing["instructions"])

    def test_failed_scriptwriting_persists_research_and_skips_fact_checking(self):
        clients = self.clients()
        clients["scriptwriting"].failure = sdk.APIConnectionError(
            message=PRIVATE, request=httpx.Request("POST", "https://api.openai.com/v1/responses"),
        )
        status, output = self.invoke(["--provider", "openai", "--live"], clients=clients)
        self.assertEqual(status, 1)
        self.assertEqual(output["status"], "failed")
        self.assertTrue(output["saved"])
        self.assertEqual(output["available_artifacts"], ["research"])
        self.assertEqual([stage["status"] for stage in output["stages"]], ["succeeded", "failed", "skipped"])
        self.assertEqual(len(clients["fact_checking"].calls), 0)
        self.assertEqual(output["local_spending"]["unknown_usage_reservations"], 1)
        self.assertNotIn(PRIVATE, json.dumps(output))
        self.assertEqual({path.name for path in Path(output["export_directory"]).iterdir()},
                         {"research.json", "workflow.json", "summary.json"})

    def test_unexpected_worker_error_is_safely_reported_after_partial_save(self):
        clients = self.clients()
        clients["scriptwriting"].failure = RuntimeError(PRIVATE)
        status, output = self.invoke(["--provider", "openai", "--live"], clients=clients)
        self.assertEqual(status, 1)
        self.assertEqual(output["error"], "WorkflowExecutionError")
        self.assertTrue(output["saved"])
        self.assertNotIn(PRIVATE, json.dumps(output))

    def test_blocking_review_findings_are_reported_without_rewrite(self):
        clients = self.clients(verdict="unsupported")
        status, output = self.invoke(["--provider", "openai", "--live"], clients=clients)
        self.assertEqual(status, 0)
        self.assertEqual(output["status"], "revision_required")
        self.assertEqual(len(output["blocking_findings"]), 2)
        self.assertTrue(all(len(client.calls) == 1 for client in clients.values()))

    def test_incomplete_review_is_explicit_even_without_blocking_findings(self):
        status, output = self.invoke(["--provider", "openai", "--live"], clients=self.clients(incomplete=True))
        self.assertEqual(status, 0)
        self.assertEqual(output["status"], "review_incomplete")
        self.assertFalse(output["review_complete"])
        self.assertEqual(output["blocking_findings"], [])
        self.assertEqual(output["publication_status"], "not_authorized")

    def test_unknown_usage_holds_reservations_without_inventing_known_cost(self):
        status, output = self.invoke(["--provider", "openai", "--live"], clients=self.clients(usage=False))
        self.assertEqual(status, 0)
        self.assertIsNone(output["local_spending"]["known_usage_cost_usd"])
        self.assertEqual(output["local_spending"]["unknown_usage_reservations"], 3)
        self.assertGreater(Decimal(output["local_spending"]["accounted_usd"]), 0)

    def test_no_export_option_keeps_saved_script_inspectable(self):
        status, output = self.invoke(["--provider", "openai", "--live", "--no-export"], clients=self.clients())
        self.assertEqual(status, 0)
        self.assertIsNone(output["narration_path"])
        self.assertIsNone(output["export_directory"])
        self.assertIn("scripts.workspace", output["inspect_command"])
        self.assertFalse((self.directory / "exports").exists())

    def test_storage_failure_preserves_unsaved_result_in_recovery_output(self):
        clients = self.clients()
        with patch("studioflow_ai.storage.repository.WorkspaceRepository.save_run", side_effect=StorageError()):
            status, output = self.invoke(["--provider", "openai", "--live"], clients=clients)
        self.assertEqual(status, 1)
        self.assertFalse(output["saved"])
        self.assertEqual(output["unsaved_run"]["result"]["status"], "awaiting_human_review")
        self.assertTrue(all(len(client.calls) == 1 for client in clients.values()))

    def test_export_failure_reports_saved_run_without_reexecuting(self):
        clients = self.clients()
        from studioflow_ai.storage import ArtifactExportError
        with patch("scripts.run_content.export_run", side_effect=ArtifactExportError()):
            status, output = self.invoke(["--provider", "openai", "--live"], clients=clients)
        self.assertEqual(status, 1)
        self.assertTrue(output["saved"])
        self.assertIn("workflow_id", output["run"])
        self.assertTrue(all(len(client.calls) == 1 for client in clients.values()))

    def test_dry_run_terminal_entry_point(self):
        process = subprocess.run([sys.executable, "-m", "scripts.run_content", *self.args(), "--dry-run"],
                                 cwd=ROOT, capture_output=True, text=True, timeout=15)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(json.loads(process.stdout)["mode"], "dry_run")


if __name__ == "__main__":
    unittest.main()
