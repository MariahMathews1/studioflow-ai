"""Persist one conventional workflow execution without retries or checkpointing."""

from collections.abc import Callable
from uuid import UUID, uuid4

from pydantic import ValidationError

from studioflow_ai.providers import AIProvider, SpendingLedger
from studioflow_ai.workflows import (
    ContentWorkflow, WorkflowExecutionError, WorkflowInputError, WorkflowRequest,
)

from .contracts import SavedWorkflowRun, SpendingAssociation
from .errors import StorageConfigurationError, StorageConflictError, StorageError
from .repository import WorkspaceRepository


ProviderFactory = Callable[[UUID], tuple[AIProvider, AIProvider, AIProvider]]


class WorkflowSaveError(StorageError):
    """Execution finished, but saving failed. Retry saving this run, not generation."""

    message = "Workflow execution ended but its result could not be saved. Do not rerun automatically."

    def __init__(self, run: SavedWorkflowRun) -> None:
        self.run = run
        super().__init__()


class PersistentWorkflowService:
    def __init__(
        self, repository: WorkspaceRepository, provider_factory: ProviderFactory, *,
        ledger: SpendingLedger | None = None,
    ) -> None:
        if ledger is not None and ledger.path.resolve() == repository.path:
            raise StorageConfigurationError()
        self.repository = repository
        self.provider_factory = provider_factory
        self.ledger = ledger

    def run(self, request: WorkflowRequest) -> SavedWorkflowRun:
        validated = None
        if isinstance(request, WorkflowRequest):
            try:
                validated = WorkflowRequest.model_validate_json(request.model_dump_json(warnings=False))
            except (ValidationError, TypeError, ValueError):
                pass
        if validated is None:
            raise WorkflowInputError()
        request = validated
        project = self.repository.get_project(request.project_id)
        if (project.topic, project.content_category) != (request.topic, request.content_category):
            raise StorageConflictError()

        budget_id = uuid4()
        providers = self.provider_factory(budget_id)
        if not isinstance(providers, tuple) or len(providers) != 3:
            raise StorageConfigurationError()
        for provider in providers:
            if not callable(getattr(provider, "generate", None)):
                raise StorageConfigurationError()
            # Existing OpenAIProvider exposes these public budget fields. Check
            # capabilities without importing vendor-specific code into the workflow.
            bound_id = getattr(provider, "budget_workflow_id", None)
            bound_ledger = getattr(provider, "ledger", None)
            if bound_id is not None or bound_ledger is not None:
                if (self.ledger is None or bound_id != budget_id or bound_ledger is not self.ledger):
                    raise StorageConfigurationError()
        spending = SpendingAssociation(
            budget_workflow_id=budget_id, ledger_path=str(self.ledger.path.resolve()),
        ) if self.ledger else None

        execution_error = None
        try:
            result = ContentWorkflow(*providers).run(request)
        except WorkflowExecutionError as exc:
            execution_error = exc
            result = exc.result
        run = SavedWorkflowRun(result=result, spending=spending)
        save_error = None
        try:
            self.repository.save_run(result, spending=spending)
        except StorageError:
            save_error = WorkflowSaveError(run)
        if execution_error is not None:
            # Keep the original exception and its private debug_exception behavior.
            # An additional safe attachment explains a simultaneous storage failure.
            if save_error is not None:
                execution_error.persistence_error = save_error
            raise execution_error
        if save_error is not None:
            raise save_error
        return run
