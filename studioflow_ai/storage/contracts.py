"""Workspace metadata composed around existing editorial/workflow contracts."""

from typing import Self
from uuid import UUID

from pydantic import AwareDatetime, ConfigDict, model_validator

from studioflow_ai.agents.research import ContentCategory
from studioflow_ai.models import ContractModel, NonEmptyText
from studioflow_ai.workflows import WorkflowResult


class ProjectRecord(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    project_id: UUID
    topic: NonEmptyText
    content_category: ContentCategory | None = None
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def validate_timestamps(self) -> Self:
        if self.updated_at < self.created_at:
            raise ValueError("project update must not precede creation")
        return self


class SpendingAssociation(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    budget_workflow_id: UUID
    ledger_path: NonEmptyText


class SavedWorkflowRun(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    result: WorkflowResult
    spending: SpendingAssociation | None = None


def run_summary(run: SavedWorkflowRun) -> dict:
    """Inspectable metadata; no alternative artifact or accounting authority."""
    result = run.result
    return {
        "workflow_id": str(result.workflow_id), "project_id": str(result.project_id),
        "topic": result.topic, "status": result.status.value,
        "started_at": result.started_at.isoformat(), "completed_at": result.completed_at.isoformat(),
        "script_id": str(result.script_id), "script_revision": result.script_revision,
        "available_artifacts": [name for name, artifact in (
            ("research", result.research), ("script", result.scriptwriting),
            ("fact_check", result.factchecking),
        ) if artifact is not None],
        "spending": run.spending.model_dump(mode="json") if run.spending else None,
        "usage": result.usage.model_dump(mode="json"),
        "is_simulated": result.is_simulated, "input_is_synthetic": result.input_is_synthetic,
        "human_approval": result.human_approval, "publication_status": result.publication_status,
        "next_action": result.next_action, "notice": result.notice,
        "research_fact_check_status": result.research.fact_check_status if result.research else None,
        "script_review_status": result.scriptwriting.script_review_status if result.scriptwriting else None,
        "fact_check_outcome": result.factchecking.outcome if result.factchecking else None,
        "failure": result.failure.model_dump(mode="json") if result.failure else None,
        "duration_warnings": list(result.scriptwriting.duration_warnings) if result.scriptwriting else [],
    }
