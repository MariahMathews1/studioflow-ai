"""Workspace persistence, safe failures, ledger mapping, and offline inspection."""

from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import traceback
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

from scripts.demo_persistence import demonstrate
from scripts.demo_workflow import make_demo_configuration, make_demo_workflow
from scripts.workspace import main as workspace_main
from studioflow_ai.agents import ResearchResult, ScriptwritingResult, FactCheckingResult
from studioflow_ai.providers import (
    BudgetExceededError, BudgetLimits, GenerationRequest, MockAIProvider, OpenAIProvider,
    ProviderTimeoutError, SpendingLedger, TERRA_PRICING,
)
from studioflow_ai.storage import (
    ArtifactExportError, PersistentWorkflowService, SavedWorkflowRun, SCHEMA_VERSION,
    SpendingAssociation, StorageConfigurationError, StorageConflictError, StorageDataError,
    StorageError, StorageInputError, StorageNotFoundError, StorageVersionError,
    WorkflowSaveError, WorkspaceRepository, export_run, run_summary,
)
from studioflow_ai.workflows import ContentWorkflow, WorkflowExecutionError, WorkflowInputError, WorkflowResult


ROOT = Path(__file__).resolve().parents[1]
PRIVATE = "PRIVATE-SOURCE-AND-EXCEPTION-DETAILS"


class FakeAPIClient:
    """Compatible Responses client, with no SDK credentials or network transport."""

    def __init__(self, content):
        self.content = content
        self.calls = []
        self.responses = self

    def with_options(self, **_):
        return self

    def create(self, **params):
        self.calls.append(params)
        return SimpleNamespace(
            model=params["model"], id="resp_fake_storage", status="completed", output=[],
            output_text=self.content, usage=SimpleNamespace(input_tokens=100, output_tokens=50),
        )


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "workspace.sqlite3"
        self.instant = datetime(2026, 12, 12, tzinfo=timezone.utc)
        self.repo = WorkspaceRepository(self.path, now=lambda: self.instant)
        self.addCleanup(self.repo.close)
        workflow, self.request = make_demo_workflow("awaiting_human_review")
        self.result = workflow.run(self.request)
        self.project_id = self.request.project_id
        self.project = self.register()
        self.addCleanup(patch.stopall)
        patch("socket.create_connection", side_effect=AssertionError("Network forbidden")).start()
        patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")).start()

    def register(self, repository=None):
        return (repository or self.repo).register_project(
            self.project_id, self.request.topic, content_category=self.request.content_category,
        )

    def factory(self, scenario="awaiting_human_review"):
        batches = []
        def create(budget_id):
            providers, _ = make_demo_configuration(scenario)
            batches.append((budget_id, providers))
            return providers
        return create, batches

    def test_schema_version_tables_constraints_and_index(self):
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertEqual(tables, {"projects", "workflow_runs"})
            self.assertTrue(db.execute("PRAGMA index_list(workflow_runs)").fetchall())
        self.assertEqual(self.repo._db.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_unsupported_schema_version_is_not_reset(self):
        path = Path(self.temp.name) / "future.sqlite3"
        with sqlite3.connect(path) as db:
            db.execute("PRAGMA user_version=99")
        with self.assertRaises(StorageVersionError):
            WorkspaceRepository(path)
        with sqlite3.connect(path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 99)

    def test_existing_unversioned_database_is_not_adopted(self):
        path = Path(self.temp.name) / "foreign.sqlite3"
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE unrelated (value TEXT)")
        with self.assertRaises(StorageVersionError):
            WorkspaceRepository(path)
        with sqlite3.connect(path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchone()[0], "unrelated")

    def test_database_initialization_is_transactional(self):
        path = Path(self.temp.name) / "initialization.sqlite3"
        with patch("studioflow_ai.storage.repository.SCHEMA", ("CREATE TABLE temporary_table(x)", "INVALID SQL")):
            with self.assertRaises(StorageError):
                WorkspaceRepository(path)
        with sqlite3.connect(path) as db:
            self.assertFalse(db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall())
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)

    def test_create_and_retrieve_project(self):
        self.assertEqual(self.repo.get_project(self.project_id), self.project)
        self.assertEqual(self.repo.list_projects(), (self.project,))
        self.assertEqual(self.project.topic, self.request.topic)
        self.assertEqual(self.project.created_at, self.instant)
        self.assertIsNone(self.repo.latest_run(self.project_id))
        self.assertEqual(self.repo.list_runs(self.project_id), ())

    def test_identical_project_registration_is_idempotent(self):
        self.instant += timedelta(days=1)
        self.assertEqual(self.register(), self.project)
        self.assertEqual(len(self.repo.list_projects()), 1)

    def test_conflicting_project_metadata_is_not_replaced(self):
        for topic, category in (("Another topic", "engineering"), (self.request.topic, "science")):
            with self.subTest(topic=topic), self.assertRaises(StorageConflictError):
                self.repo.register_project(self.project_id, topic, content_category=category)
        self.assertEqual(self.repo.get_project(self.project_id), self.project)

    def test_invalid_project_input_and_identifiers_are_safe(self):
        for topic, category in ((" ", "engineering"), (PRIVATE, "unknown")):
            with self.subTest(topic=topic), self.assertRaises(StorageInputError) as caught:
                self.repo.register_project(uuid4(), topic, content_category=category)
            self.assertIsNone(caught.exception.__context__)
            self.assertNotIn(PRIVATE, str(caught.exception))
        with self.assertRaises(StorageInputError):
            self.repo.get_project("../../private")

    def test_parameterized_topic_cannot_execute_sql(self):
        topic = "'); DROP TABLE projects; --"
        project = self.repo.register_project(uuid4(), topic)
        self.assertEqual(self.repo.get_project(project.project_id).topic, topic)
        self.assertEqual(len(self.repo.list_projects()), 2)

    def test_unknown_project_and_workflow(self):
        for operation in (self.repo.get_project, self.repo.load_run, self.repo.list_runs, self.repo.latest_run):
            with self.subTest(operation=operation.__name__), self.assertRaises(StorageNotFoundError):
                operation(uuid4())

    def test_complete_result_round_trip_and_artifact_access(self):
        self.instant += timedelta(seconds=3)
        saved = self.repo.save_run(self.result)
        loaded = self.repo.load_run(self.result.workflow_id)
        self.assertEqual(loaded, saved)
        self.assertEqual(loaded.result, self.result)
        self.assertIsInstance(loaded.result.research, ResearchResult)
        self.assertIsInstance(loaded.result.scriptwriting, ScriptwritingResult)
        self.assertIsInstance(loaded.result.factchecking, FactCheckingResult)
        self.assertEqual(loaded.result.scriptwriting.script.revision, self.request.script_revision)
        self.assertEqual(loaded.result.events, self.result.events)
        self.assertEqual(SavedWorkflowRun.model_validate_json(loaded.model_dump_json()), loaded)
        self.assertEqual(self.repo.get_project(self.project_id).updated_at, self.instant)
        self.assertEqual(self.repo.get_project(self.project_id).created_at, self.project.created_at)

    def test_connection_close_and_restart_preserves_data(self):
        self.repo.save_run(self.result)
        self.repo.close()
        with WorkspaceRepository(self.path, create=False) as reopened:
            self.assertEqual(reopened.load_run(self.result.workflow_id).result, self.result)
        with self.assertRaises(StorageError):
            reopened.list_projects()

    def test_actual_separate_process_can_inspect_saved_result(self):
        self.repo.save_run(self.result)
        process = subprocess.run([sys.executable, "-m", "scripts.workspace", "--database", str(self.path),
                                  "run", str(self.result.workflow_id)], cwd=ROOT,
                                 capture_output=True, text=True, timeout=15)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(json.loads(process.stdout)["run"]["status"], "awaiting_human_review")

    def test_multiple_runs_and_latest_are_ordered_by_start_time(self):
        self.repo.save_run(self.result)
        second = make_demo_workflow("provider_failure")[0].run(self.request)
        self.repo.save_run(second)
        self.assertEqual([run.result.workflow_id for run in self.repo.list_runs(self.project_id)],
                         [second.workflow_id, self.result.workflow_id])
        self.assertEqual(self.repo.latest_run(self.project_id).result, second)

    def test_duplicate_save_is_idempotent_without_updating_project(self):
        first = self.repo.save_run(self.result)
        project = self.repo.get_project(self.project_id)
        self.instant += timedelta(days=1)
        self.assertEqual(self.repo.save_run(self.result), first)
        self.assertEqual(self.repo.get_project(self.project_id), project)

    def test_conflicting_run_cannot_silently_replace_existing(self):
        self.repo.save_run(self.result)
        changed = self.result.model_copy(update={"notice": self.result.notice + " changed"})
        with self.assertRaises(StorageConflictError):
            self.repo.save_run(changed)
        self.assertEqual(self.repo.load_run(self.result.workflow_id).result, self.result)

    def test_conflicting_spending_association_cannot_replace_existing(self):
        association = SpendingAssociation(budget_workflow_id=uuid4(), ledger_path="/fictional/spending.sqlite3")
        self.repo.save_run(self.result, spending=association)
        with self.assertRaises(StorageConflictError):
            self.repo.save_run(self.result)

    def test_budget_scope_cannot_be_reused_for_another_run(self):
        association = SpendingAssociation(budget_workflow_id=uuid4(), ledger_path="/fictional/spending.sqlite3")
        self.repo.save_run(self.result, spending=association)
        another = self.result.model_copy(update={"workflow_id": uuid4()})
        with self.assertRaises(StorageConflictError):
            self.repo.save_run(another, spending=association)
        self.assertEqual(len(self.repo.list_runs(self.project_id)), 1)

    def test_saving_requires_registered_matching_project(self):
        with WorkspaceRepository(Path(self.temp.name) / "empty.sqlite3") as empty:
            with self.assertRaises(StorageNotFoundError):
                empty.save_run(self.result)
        self.repo.register_project(uuid4(), "Other project")
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE projects SET topic='Different topic' WHERE project_id=?", (str(self.project_id),))
        with self.assertRaises(StorageConflictError):
            self.repo.save_run(self.result)

    def test_sql_foreign_key_integrity_is_enforced(self):
        self.repo.save_run(self.result)
        with self.assertRaises(sqlite3.IntegrityError):
            with self.repo._db:
                self.repo._db.execute("DELETE FROM projects WHERE project_id=?", (str(self.project_id),))
        self.assertEqual(self.repo.load_run(self.result.workflow_id).result, self.result)

    def test_run_insert_and_project_update_are_atomic(self):
        # Inject a failure AFTER the run insert using an SQLite trigger.
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TRIGGER fail_update BEFORE UPDATE ON projects BEGIN SELECT RAISE(ABORT, 'PRIVATE'); END")
        with self.assertRaises(StorageError) as caught:
            self.repo.save_run(self.result)
        self.assertIsNone(caught.exception.__context__)
        self.assertNotIn("PRIVATE", str(caught.exception))
        self.assertEqual(self.repo.list_runs(self.project_id), ())
        self.assertEqual(self.repo.get_project(self.project_id), self.project)

    def test_invalid_input_cannot_bypass_existing_result_validation(self):
        for invalid in (None, self.result.model_copy(update={"human_approval": "approved"}),
                        self.result.model_copy(update={"script_revision": 99})):
            with self.subTest(invalid=type(invalid)), self.assertRaises(StorageInputError):
                self.repo.save_run(invalid)
        self.assertEqual(self.repo.list_runs(self.project_id), ())

    def test_invalid_stored_json_is_not_returned_or_echoed(self):
        self.repo.save_run(self.result)
        for content in ('{"private":"' + PRIVATE + '"}', "malformed " + PRIVATE):
            with sqlite3.connect(self.path) as db:
                db.execute("PRAGMA ignore_check_constraints=ON")
                db.execute("UPDATE workflow_runs SET result_json=?", (content,))
            with self.assertRaises(StorageDataError) as caught:
                self.repo.load_run(self.result.workflow_id)
            self.assertIsNone(caught.exception.__context__)
            self.assertNotIn(PRIVATE, "".join(traceback.format_exception(caught.exception)))

    def test_column_metadata_must_match_the_validated_json(self):
        self.repo.save_run(self.result)
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE workflow_runs SET status='failed'")
        with self.assertRaises(StorageDataError):
            self.repo.load_run(self.result.workflow_id)

    def test_invalid_stored_project_is_rejected(self):
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE projects SET updated_at='invalid'")
        with self.assertRaises(StorageDataError):
            self.repo.get_project(self.project_id)

    def test_partial_script_claim_references_reuse_aggregate_validation(self):
        providers, request = make_demo_configuration("awaiting_human_review")
        providers = (providers[0], providers[1], MockAIProvider([ProviderTimeoutError()]))
        result = ContentWorkflow(*providers).run(request)
        self.repo.save_run(result)
        data = result.model_dump(mode="json")
        data["latest_artifact"]["script"]["segments"][1]["claim_ids"] = [str(uuid4())]
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE workflow_runs SET result_json=?", (json.dumps(data),))
        with self.assertRaises(StorageDataError):
            self.repo.load_run(result.workflow_id)
        invalid = WorkflowResult.model_validate(data)
        with self.assertRaises(StorageInputError):
            self.repo.save_run(invalid)

    def test_service_persists_success_with_actual_handoffs(self):
        factory, batches = self.factory()
        saved = PersistentWorkflowService(self.repo, factory).run(self.request)
        self.assertEqual(saved.result.status, "awaiting_human_review")
        self.assertEqual(self.repo.load_run(saved.result.workflow_id), saved)
        self.assertEqual([len(provider.requests) for provider in batches[0][1]], [1, 1, 1])
        self.assertEqual(saved.result.scriptwriting.research, saved.result.research)
        self.assertEqual(saved.result.factchecking.request.scriptwriting, saved.result.scriptwriting)

    def test_service_persists_expected_failure_partial_artifacts_and_skips(self):
        factory, batches = self.factory("provider_failure")
        saved = PersistentWorkflowService(self.repo, factory).run(self.request)
        loaded = self.repo.load_run(saved.result.workflow_id)
        self.assertEqual(loaded.result.status, "failed")
        self.assertIsNotNone(loaded.result.research)
        self.assertIsNone(loaded.result.scriptwriting)
        self.assertEqual(loaded.result.failure.code, "provider_timeout")
        self.assertEqual([len(provider.requests) for provider in batches[0][1]], [1, 1, 0])

    def test_service_preserves_failures_at_every_stage(self):
        for index in range(3):
            providers, _ = make_demo_configuration("awaiting_human_review")
            providers = tuple(MockAIProvider([ProviderTimeoutError()]) if position == index else provider
                              for position, provider in enumerate(providers))
            saved = PersistentWorkflowService(self.repo, lambda _: providers).run(self.request)
            loaded = self.repo.load_run(saved.result.workflow_id)
            self.assertEqual(loaded.result.status, "failed")
            self.assertEqual(loaded.result.research is not None, index >= 1)
            self.assertEqual(loaded.result.scriptwriting is not None, index >= 2)
            self.assertEqual([stage.status for stage in loaded.result.stages],
                             ["succeeded"] * index + ["failed"] + ["skipped"] * (2 - index))

    def test_service_storage_error_from_real_sql_failure_never_reruns_work(self):
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TRIGGER fail_run BEFORE INSERT ON workflow_runs BEGIN SELECT RAISE(ABORT, 'PRIVATE'); END")
        factory, batches = self.factory()
        with self.assertRaises(WorkflowSaveError) as caught:
            PersistentWorkflowService(self.repo, factory).run(self.request)
        self.assertIsNone(caught.exception.__context__)
        self.assertEqual([len(provider.requests) for provider in batches[0][1]], [1, 1, 1])
        self.assertEqual(self.repo.list_runs(self.project_id), ())

    def test_service_persists_unexpected_safe_partial_result_and_reraises(self):
        class BrokenProvider:
            def generate(self, request):
                raise RuntimeError(PRIVATE)
        providers, _ = make_demo_configuration("awaiting_human_review")
        service = PersistentWorkflowService(self.repo, lambda budget_id: (providers[0], BrokenProvider(), providers[2]))
        with self.assertRaises(WorkflowExecutionError) as caught:
            service.run(self.request)
        error = caught.exception
        loaded = self.repo.load_run(error.result.workflow_id)
        self.assertEqual(loaded.result, error.result)
        self.assertIsNotNone(loaded.result.research)
        self.assertIn(PRIVATE, str(error.debug_exception))
        self.assertNotIn(PRIVATE, loaded.model_dump_json())
        self.assertIsNone(error.__context__)

    def test_storage_failure_retains_unsaved_result_without_rerunning_agents(self):
        factory, batches = self.factory()
        service = PersistentWorkflowService(self.repo, factory)
        with patch.object(self.repo, "save_run", side_effect=StorageError()):
            with self.assertRaises(WorkflowSaveError) as caught:
                service.run(self.request)
        error = caught.exception
        self.assertIsNone(error.__context__)
        self.assertEqual(error.run.result.status, "awaiting_human_review")
        self.assertEqual([len(provider.requests) for provider in batches[0][1]], [1, 1, 1])
        self.assertEqual(self.repo.list_runs(self.project_id), ())
        self.repo.save_run(error.run.result, spending=error.run.spending)
        self.assertEqual(len(self.repo.list_runs(self.project_id)), 1)
        self.assertEqual(len(batches), 1)

    def test_simultaneous_workflow_and_storage_failure_preserves_original_error(self):
        class BrokenProvider:
            def generate(self, request):
                raise RuntimeError(PRIVATE)
        providers, _ = make_demo_configuration("awaiting_human_review")
        service = PersistentWorkflowService(self.repo, lambda _: (providers[0], BrokenProvider(), providers[2]))
        with patch.object(self.repo, "save_run", side_effect=StorageError()):
            with self.assertRaises(WorkflowExecutionError) as caught:
                service.run(self.request)
        self.assertIsInstance(caught.exception.persistence_error, WorkflowSaveError)
        self.assertEqual(caught.exception.persistence_error.run.result, caught.exception.result)
        self.assertIsNone(caught.exception.__context__)

    def test_invalid_request_or_closed_storage_does_not_construct_providers(self):
        factory, batches = self.factory()
        service = PersistentWorkflowService(self.repo, factory)
        with self.assertRaises(WorkflowInputError):
            service.run(self.request.model_copy(update={"sources": ()}))
        with self.assertRaises(StorageConflictError):
            service.run(self.request.model_copy(update={"content_category": "science"}))
        self.repo.close()
        with self.assertRaises(StorageError):
            service.run(self.request)
        self.assertFalse(batches)

    def test_service_preserves_revision_and_incomplete_editorial_outcomes(self):
        for scenario, status in (("revision_required", "revision_required"), ("review_incomplete", "review_incomplete")):
            providers, request = make_demo_configuration(scenario)
            run = PersistentWorkflowService(self.repo, lambda _: providers).run(request)
            self.assertEqual(self.repo.load_run(run.result.workflow_id).result.status, status)
            self.assertEqual(run.result.script_revision, request.script_revision)

    def test_budget_mapping_uses_fake_openai_clients_and_one_authoritative_ledger(self):
        ledger = SpendingLedger(Path(self.temp.name) / "spending.sqlite3")
        # An unrelated prior reservation models existing history; leave it intact.
        prior_id = ledger.reserve(uuid4(), TERRA_PRICING,
                                  input_tokens=1, max_output_tokens=1)
        prior = ledger.records()[0]
        clients = [FakeAPIClient(content) for content in (
            self.result.research.brief.model_dump_json(), self.result.scriptwriting.script.model_dump_json(),
            self.result.factchecking.report.model_dump_json(),
        )]
        budgets = []
        def factory(budget_id):
            budgets.append(budget_id)
            return tuple(OpenAIProvider(ledger=ledger, budget_workflow_id=budget_id, client=client, allow_live=True)
                         for client in clients)
        service = PersistentWorkflowService(self.repo, factory, ledger=ledger)
        saved = service.run(self.request)
        self.assertEqual(saved.spending.budget_workflow_id, budgets[0])
        self.assertNotEqual(saved.result.workflow_id, budgets[0])
        self.assertEqual(saved.spending.ledger_path, str(ledger.path.resolve()))
        self.assertEqual(self.repo.load_run(saved.result.workflow_id).spending, saved.spending)
        self.assertEqual({row.workflow_id for row in ledger.records()[1:]}, {budgets[0]})
        self.assertEqual(len(ledger.records()), 4)
        self.assertEqual(ledger.records()[0], prior)
        self.assertEqual(ledger.records()[0].reservation_id, prior_id)
        self.assertEqual(ledger.limits, BudgetLimits())
        self.assertTrue(all(len(client.calls) == 1 for client in clients))
        with self.assertRaises(BudgetExceededError):
            factory(budgets[0])[0].generate(GenerationRequest(
                task="offline-limit-check", system_instructions="Test", user_prompt="Test",
            ))

    def test_each_service_execution_gets_a_distinct_budget_scope(self):
        ledger = SpendingLedger(Path(self.temp.name) / "spending.sqlite3")
        factory, batches = self.factory()
        service = PersistentWorkflowService(self.repo, factory, ledger=ledger)
        first, second = service.run(self.request), service.run(self.request)
        self.assertNotEqual(first.spending.budget_workflow_id, second.spending.budget_workflow_id)
        self.assertEqual(first.spending.budget_workflow_id, batches[0][0])
        self.assertEqual(second.spending.budget_workflow_id, batches[1][0])
        # Mock execution creates associations, but never fictional billing entries.
        self.assertFalse(ledger.records())

    def test_mismatched_provider_budget_or_ledger_is_rejected_before_calls(self):
        ledger = SpendingLedger(Path(self.temp.name) / "spending.sqlite3")
        other_ledger = SpendingLedger(Path(self.temp.name) / "other.sqlite3")
        for wrong in ("identifier", "ledger", "missing_service_ledger"):
            clients = [FakeAPIClient("{}") for _ in range(3)]
            def factory(budget_id):
                return tuple(OpenAIProvider(
                    ledger=other_ledger if wrong == "ledger" else ledger,
                    budget_workflow_id=uuid4() if wrong == "identifier" else budget_id,
                    client=client, allow_live=True,
                ) for client in clients)
            with self.subTest(wrong=wrong), self.assertRaises(StorageConfigurationError):
                PersistentWorkflowService(self.repo, factory,
                                          ledger=None if wrong == "missing_service_ledger" else ledger).run(self.request)
            self.assertTrue(all(not client.calls for client in clients))
        self.assertFalse(ledger.records())
        self.assertFalse(other_ledger.records())

    def test_workspace_cannot_initialize_over_spending_history(self):
        path = Path(self.temp.name) / "spending.sqlite3"
        ledger = SpendingLedger(path)
        ledger.reserve(uuid4(), TERRA_PRICING, input_tokens=100, max_output_tokens=100)
        before = ledger.records()
        with self.assertRaises(StorageVersionError):
            WorkspaceRepository(path)
        self.assertEqual(ledger.records(), before)
        with sqlite3.connect(path) as db:
            self.assertEqual({row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}, {"spending"})

    def test_exports_only_available_artifacts_with_full_provenance(self):
        for scenario, expected in (("awaiting_human_review", {"workflow.json", "summary.json", "research.json", "script.json", "fact_check.json"}),
                                   ("provider_failure", {"workflow.json", "summary.json", "research.json"})):
            factory, _ = self.factory(scenario)
            run = PersistentWorkflowService(self.repo, factory).run(self.request)
            destination = export_run(self.repo, run.result.workflow_id)
            self.assertEqual({path.name for path in destination.iterdir()}, expected)
            self.assertEqual(destination.parent.name, str(self.project_id))
            self.assertEqual(destination.name, str(run.result.workflow_id))
            self.assertEqual(WorkflowResult.model_validate_json((destination / "workflow.json").read_text()), run.result)
            summary = json.loads((destination / "summary.json").read_text())
            self.assertTrue(summary["is_simulated"])
            self.assertTrue(summary["input_is_synthetic"])
            self.assertEqual(summary["human_approval"], "not_approved")
            self.assertEqual(summary["publication_status"], "not_authorized")
            if run.result.scriptwriting:
                self.assertEqual(ScriptwritingResult.model_validate_json((destination / "script.json").read_text()), run.result.scriptwriting)

    def test_exported_envelopes_are_valid_existing_contracts(self):
        self.repo.save_run(self.result)
        destination = export_run(self.repo, self.result.workflow_id)
        self.assertEqual(ResearchResult.model_validate_json((destination / "research.json").read_text()), self.result.research)
        self.assertEqual(FactCheckingResult.model_validate_json((destination / "fact_check.json").read_text()), self.result.factchecking)

    def test_export_retains_spending_reference_without_recalculating_cost(self):
        spending = SpendingAssociation(budget_workflow_id=uuid4(), ledger_path="/fictional/spending.sqlite3")
        self.repo.save_run(self.result, spending=spending)
        destination = export_run(self.repo, self.result.workflow_id)
        summary = json.loads((destination / "summary.json").read_text())
        self.assertEqual(summary["spending"], spending.model_dump(mode="json"))
        self.assertNotIn("cost", summary)

    def test_empty_partial_workflow_exports_no_fabricated_artifacts(self):
        run = ContentWorkflow(MockAIProvider([ProviderTimeoutError()]), MockAIProvider([]), MockAIProvider([])).run(self.request)
        self.repo.save_run(run)
        destination = export_run(self.repo, run.workflow_id)
        self.assertEqual({path.name for path in destination.iterdir()}, {"summary.json", "workflow.json"})

    def test_export_is_idempotent_and_does_not_overwrite_modified_copies(self):
        self.repo.save_run(self.result)
        destination = export_run(self.repo, self.result.workflow_id)
        self.assertEqual(export_run(self.repo, self.result.workflow_id), destination)
        (destination / "script.json").write_text("local edit")
        with self.assertRaises(ArtifactExportError):
            export_run(self.repo, self.result.workflow_id)
        self.assertEqual((destination / "script.json").read_text(), "local edit")
        self.assertEqual(self.repo.load_run(self.result.workflow_id).result, self.result)

    def test_export_failure_cleans_staging_and_leaves_database_unchanged(self):
        self.repo.save_run(self.result)
        with patch("studioflow_ai.storage.export.Path.write_text", side_effect=OSError(PRIVATE)):
            with self.assertRaises(ArtifactExportError) as caught:
                export_run(self.repo, self.result.workflow_id)
        self.assertIsNone(caught.exception.__context__)
        self.assertFalse(list(self.path.parent.glob("exports/**/.export-*")))
        self.assertEqual(self.repo.load_run(self.result.workflow_id).result, self.result)

    def test_export_rejects_symlink_redirection(self):
        self.repo.save_run(self.result)
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        (self.path.parent / "exports").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ArtifactExportError):
            export_run(self.repo, self.result.workflow_id)
        self.assertEqual(list(outside.iterdir()), [])

    def test_cli_inspection_and_export_commands(self):
        self.repo.save_run(self.result)
        for args, key in ((["projects"], "projects"), (["project", str(self.project_id)], "project"),
                          (["runs", str(self.project_id)], "runs"), (["latest", str(self.project_id)], "run"),
                          (["run", str(self.result.workflow_id)], "run"),
                          (["run", str(self.result.workflow_id), "--full"], "run"),
                          (["export", str(self.result.workflow_id)], "export_directory")):
            stream = StringIO()
            with self.subTest(args=args), redirect_stdout(stream):
                self.assertEqual(workspace_main(["--database", str(self.path), *args]), 0)
            self.assertIn(key, json.loads(stream.getvalue()))

    def test_cli_can_create_project_without_agents_or_network(self):
        stream = StringIO()
        path = Path(self.temp.name) / "new.sqlite3"
        with redirect_stdout(stream):
            status = workspace_main(["--database", str(path), "create-project", "--topic", "A future topic",
                                     "--category", "science"])
        self.assertEqual(status, 0)
        with WorkspaceRepository(path, create=False) as reopened:
            self.assertEqual(len(reopened.list_projects()), 1)
        self.assertEqual(json.loads(stream.getvalue())["project"]["topic"], "A future topic")

    def test_cli_missing_database_fails_safely_without_creating_one(self):
        path = Path(self.temp.name) / "missing.sqlite3"
        stream = StringIO()
        with redirect_stdout(stream):
            self.assertEqual(workspace_main(["--database", str(path), "projects"]), 1)
        self.assertEqual(json.loads(stream.getvalue())["error"], "StorageNotFoundError")
        self.assertFalse(path.exists())

    def test_offline_demo_reopens_and_exports_success_and_partial_failure(self):
        result = demonstrate(Path(self.temp.name) / "demos")
        self.assertTrue(result["connection_reopened"])
        self.assertEqual([run["status"] for run in result["runs"]], ["awaiting_human_review", "failed"])
        self.assertTrue(all(run["round_trip_equal"] for run in result["runs"]))
        self.assertTrue(all(run["spending"] is None for run in result["runs"]))
        self.assertIn("UNSUITABLE FOR PUBLICATION", result["notice"])
        self.assertNotEqual(Path(result["database"]), self.path)

    def test_demo_and_cli_run_with_network_and_live_client_blocked(self):
        code = """import runpy
import sys
from unittest.mock import patch
sys.argv = ['demo_persistence', '--directory', sys.argv[1]]
with patch('socket.create_connection', side_effect=AssertionError('Network forbidden')), \\
     patch('socket.getaddrinfo', side_effect=AssertionError('DNS forbidden')), \\
     patch('socket.socket.connect', side_effect=AssertionError('Network forbidden')), \\
     patch('studioflow_ai.providers.openai.sdk.OpenAI', side_effect=AssertionError('Live client forbidden')):
    runpy.run_module('scripts.demo_persistence', run_name='__main__')
"""
        process = subprocess.run([sys.executable, "-W", "error", "-c", code,
                                  str(Path(self.temp.name) / "isolated-demo")], cwd=ROOT,
                                 capture_output=True, text=True, timeout=15)
        self.assertEqual(process.returncode, 0, process.stderr)
        data = json.loads(process.stdout)
        self.assertTrue(data["connection_reopened"])


if __name__ == "__main__":
    unittest.main()
