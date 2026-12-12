"""In-memory workflow records, safe failures, events, and usage subtotals."""

from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import AwareDatetime, ConfigDict, Field, model_validator

from studioflow_ai.agents import FactCheckingResult, ResearchRequest, ResearchResult
from studioflow_ai.agents.scriptwriting import ScriptwritingResult, WordsPerMinute
from studioflow_ai.models import ContractModel, NonEmptyText, PositiveInteger
from studioflow_ai.providers import TokenUsage


NonnegativeInteger = Annotated[int, Field(ge=0, strict=True)]
ElapsedSeconds = Annotated[float, Field(ge=0, strict=True)]


class WorkflowStatus(StrEnum):
    PENDING = "pending"
    RESEARCHING = "researching"
    SCRIPTWRITING = "scriptwriting"
    FACT_CHECKING = "fact_checking"
    AWAITING_HUMAN_REVIEW = "awaiting_human_review"
    REVISION_REQUIRED = "revision_required"
    REVIEW_INCOMPLETE = "review_incomplete"
    FAILED = "failed"


class WorkflowStage(StrEnum):
    RESEARCH = "research"
    SCRIPTWRITING = "scriptwriting"
    FACT_CHECKING = "fact_checking"


STAGES = tuple(WorkflowStage)
ACTIVE_STATUSES = (
    WorkflowStatus.RESEARCHING, WorkflowStatus.SCRIPTWRITING, WorkflowStatus.FACT_CHECKING,
)
OUTCOME_STATUSES = {
    "ready_for_human_review": WorkflowStatus.AWAITING_HUMAN_REVIEW,
    "revision_required": WorkflowStatus.REVISION_REQUIRED,
    "incomplete_review": WorkflowStatus.REVIEW_INCOMPLETE,
}
NEXT_ACTIONS = {
    WorkflowStatus.AWAITING_HUMAN_REVIEW: "human_review",
    WorkflowStatus.REVISION_REQUIRED: "address_findings",
    WorkflowStatus.REVIEW_INCOMPLETE: "complete_review",
    WorkflowStatus.FAILED: "inspect_failure",
}
TRANSITIONS = {
    WorkflowStatus.PENDING: {WorkflowStatus.RESEARCHING},
    WorkflowStatus.RESEARCHING: {WorkflowStatus.SCRIPTWRITING, WorkflowStatus.FAILED},
    WorkflowStatus.SCRIPTWRITING: {WorkflowStatus.FACT_CHECKING, WorkflowStatus.FAILED},
    WorkflowStatus.FACT_CHECKING: {*OUTCOME_STATUSES.values(), WorkflowStatus.FAILED},
}


class WorkflowRequest(ResearchRequest):
    """Reuse all existing research context, evidence, and input validation."""

    script_id: UUID = Field(default_factory=uuid4)
    script_revision: PositiveInteger = 1
    editorial_angle: NonEmptyText | None = None
    tone: NonEmptyText | None = None
    words_per_minute: WordsPerMinute = 150.0


class FailureCode(StrEnum):
    AUTHENTICATION = "authentication_error"
    RATE_LIMIT = "rate_limit"
    TIMEOUT = "provider_timeout"
    INVALID_RESPONSE = "invalid_response"
    MOCK_EXHAUSTED = "mock_responses_exhausted"
    PROVIDER = "provider_error"
    AGENT_INPUT = "agent_input_error"
    UNEXPECTED = "unexpected_error"


class WorkflowFailure(ContractModel):
    code: FailureCode
    retryable: Annotated[bool, Field(strict=True)] = False
    # No arbitrary exception text, traceback, input, or validator context.


class StageExecution(ContractModel):
    stage: WorkflowStage
    status: Literal["succeeded", "failed", "skipped"]
    started_at: AwareDatetime | None = None
    completed_at: AwareDatetime | None = None
    elapsed_seconds: ElapsedSeconds | None = None
    artifact_id: UUID | None = None
    provider: NonEmptyText | None = None
    model: NonEmptyText | None = None
    request_id: NonEmptyText | None = None
    provider_is_simulated: Annotated[bool, Field(strict=True)] | None = None
    response_status: Literal["completed", "length_limited", "refused"] | None = None
    usage: TokenUsage | None = None
    failure: WorkflowFailure | None = None

    @model_validator(mode="after")
    def validate_execution(self) -> Self:
        if self.status == "skipped":
            fields = self.model_dump(exclude={"schema_version", "stage", "status"})
            if any(value is not None for value in fields.values()):
                raise ValueError("skipped stages cannot report execution or usage")
            return self
        if any(value is None for value in (
            self.started_at, self.completed_at, self.elapsed_seconds,
        )):
            raise ValueError("executed stages require timestamps and elapsed duration")
        if self.status == "succeeded":
            if self.artifact_id is None or self.failure is not None:
                raise ValueError("successful stages require an artifact and no failure")
            if self.provider_is_simulated is None:
                raise ValueError("successful stages require provider response metadata")
        elif self.failure is None or self.artifact_id is not None:
            raise ValueError("failed stages require a failure and no completed artifact")
        if self.provider_is_simulated is None:
            if any(value is not None for value in (
                self.provider, self.model, self.request_id, self.usage, self.response_status,
            )):
                raise ValueError("unobserved responses cannot report provider metadata")
        elif self.provider is None or self.model is None or self.response_status is None:
            raise ValueError("observed responses require provider/model/status metadata")
        if self.usage is not None and self.usage.is_simulated != self.provider_is_simulated:
            raise ValueError("usage origin must match the current provider response")
        return self


EventKind = Literal[
    "workflow_started", "stage_started", "stage_completed", "stage_failed",
    "stage_skipped", "editorial_outcome", "workflow_terminated",
]
EVENT_MESSAGES = {
    "workflow_started": "Workflow started.", "stage_started": "Stage started.",
    "stage_completed": "Stage completed.", "stage_failed": "Stage failed.",
    "stage_skipped": "Stage skipped after upstream failure.",
    "editorial_outcome": "Editorial outcome determined.",
    "workflow_terminated": "Workflow terminated.",
}


class WorkflowEvent(ContractModel):
    sequence: PositiveInteger
    kind: EventKind
    timestamp: AwareDatetime
    status: WorkflowStatus
    stage: WorkflowStage | None = None
    message: NonEmptyText

    @model_validator(mode="after")
    def validate_message(self) -> Self:
        if self.message != EVENT_MESSAGES[self.kind]:
            raise ValueError("workflow event messages must use fixed safe text")
        if self.kind.startswith("stage_") != (self.stage is not None):
            raise ValueError("stage events require a stage; workflow events do not")
        return self


class WorkflowUsageSummary(ContractModel):
    actual_known_input_tokens: NonnegativeInteger = 0
    actual_known_output_tokens: NonnegativeInteger = 0
    simulated_known_input_tokens: NonnegativeInteger = 0
    simulated_known_output_tokens: NonnegativeInteger = 0
    unknown_input_stages: tuple[WorkflowStage, ...] = ()
    unknown_output_stages: tuple[WorkflowStage, ...] = ()
    unknown_origin_stages: tuple[WorkflowStage, ...] = ()

    @classmethod
    def from_stages(cls, stages: tuple[StageExecution, ...]) -> Self:
        totals = {
            "actual_known_input_tokens": 0, "actual_known_output_tokens": 0,
            "simulated_known_input_tokens": 0, "simulated_known_output_tokens": 0,
        }
        missing = {"input": [], "output": [], "origin": []}
        for stage in stages:
            if stage.status == "skipped":
                continue
            if stage.provider_is_simulated is None:
                missing["origin"].append(stage.stage)
            origin = "simulated" if stage.provider_is_simulated else "actual"
            for component in ("input", "output"):
                value = getattr(stage.usage, f"{component}_tokens", None)
                if value is None:
                    missing[component].append(stage.stage)
                else:
                    totals[f"{origin}_known_{component}_tokens"] += value
        return cls(**totals, **{
            f"unknown_{key}_stages": tuple(value) for key, value in missing.items()
        })


class WorkflowResult(ContractModel):
    """One composed artifact tree; properties expose available upstream results."""

    model_config = ConfigDict(hide_input_in_errors=True)

    workflow_id: UUID
    project_id: UUID
    topic: NonEmptyText
    script_id: UUID
    script_revision: PositiveInteger
    status: WorkflowStatus
    started_at: AwareDatetime
    completed_at: AwareDatetime
    elapsed_seconds: ElapsedSeconds
    latest_artifact: ResearchResult | ScriptwritingResult | FactCheckingResult | None = None
    stages: tuple[StageExecution, ...]
    events: tuple[WorkflowEvent, ...]
    usage: WorkflowUsageSummary
    is_simulated: Annotated[bool, Field(strict=True)] | None
    input_is_synthetic: Annotated[bool, Field(strict=True)]
    notice: NonEmptyText
    next_action: Literal["human_review", "address_findings", "complete_review", "inspect_failure"]
    human_approval: Literal["not_approved"] = "not_approved"
    publication_status: Literal["not_authorized"] = "not_authorized"

    @property
    def research(self) -> ResearchResult | None:
        if self.factchecking is not None:
            return self.factchecking.request.research
        if isinstance(self.latest_artifact, ScriptwritingResult):
            return self.latest_artifact.research
        return self.latest_artifact

    @property
    def scriptwriting(self) -> ScriptwritingResult | None:
        if self.factchecking is not None:
            return self.factchecking.request.scriptwriting
        if isinstance(self.latest_artifact, ScriptwritingResult):
            return self.latest_artifact
        return None

    @property
    def factchecking(self) -> FactCheckingResult | None:
        if isinstance(self.latest_artifact, FactCheckingResult):
            return self.latest_artifact
        return None

    @property
    def failure(self) -> WorkflowFailure | None:
        return next((stage.failure for stage in self.stages if stage.status == "failed"), None)

    @model_validator(mode="after")
    def validate_lifecycle(self) -> Self:
        if tuple(stage.stage for stage in self.stages) != STAGES:
            raise ValueError("workflow must record all three stages in order")
        if self.status not in NEXT_ACTIONS or self.next_action != NEXT_ACTIONS[self.status]:
            raise ValueError("workflow status and next action must be terminal and consistent")
        statuses = [stage.status for stage in self.stages]
        if self.status == WorkflowStatus.FAILED:
            if statuses.count("failed") != 1:
                raise ValueError("failed workflows require exactly one failed stage")
            index = statuses.index("failed")
            if statuses != ["succeeded"] * index + ["failed"] + ["skipped"] * (2 - index):
                raise ValueError("failed workflows must stop and skip downstream stages")
        elif statuses != ["succeeded"] * 3 or self.factchecking is None:
            raise ValueError("editorial outcomes require all stages to succeed")
        if (self.factchecking is not None
                and self.status != OUTCOME_STATUSES[self.factchecking.outcome]):
            raise ValueError("workflow status must match factual review outcome")
        available = (self.research, self.scriptwriting, self.factchecking)
        for stage, artifact in zip(self.stages, available):
            if (stage.status == "succeeded") != (artifact is not None):
                raise ValueError("completed artifacts must match successful stage records")
            if artifact is not None:
                artifact_id = (
                    artifact.brief.id if isinstance(artifact, ResearchResult)
                    else artifact.script.id if isinstance(artifact, ScriptwritingResult)
                    else artifact.report.research_report.id
                )
                origin = (
                    artifact.is_simulated if isinstance(artifact, ResearchResult)
                    else artifact.provider_is_simulated
                )
                if (stage.artifact_id, stage.provider, stage.model, stage.request_id,
                    stage.usage, stage.provider_is_simulated, stage.response_status) != (
                    artifact_id, artifact.provider, artifact.model, artifact.request_id,
                    artifact.usage, origin, "completed",
                ):
                    raise ValueError("stage metadata must match its completed artifact")
        if self.research is not None:
            if (self.research.brief.project_id != self.project_id
                    or self.research.input_is_synthetic != self.input_is_synthetic):
                raise ValueError("workflow must preserve project and synthetic provenance")
        if self.scriptwriting is not None:
            script = self.scriptwriting.script
            if (script.project_id, script.id, script.revision, script.research_brief_id) != (
                self.project_id, self.script_id, self.script_revision, self.research.brief.id,
            ):
                raise ValueError("workflow script identity and research references must match")
        expected_usage = WorkflowUsageSummary.from_stages(self.stages)
        if self.usage != expected_usage:
            raise ValueError("usage summary must match executed stages")
        origins = [s.provider_is_simulated for s in self.stages if s.status != "skipped"]
        simulated = True if True in origins else (None if None in origins else False)
        if self.is_simulated != simulated:
            raise ValueError("workflow simulation must include all observed stage origins")
        if (self.is_simulated or self.input_is_synthetic) and (
            "UNSUITABLE FOR PUBLICATION" not in self.notice
        ):
            raise ValueError("simulated/synthetic workflows require a visible publication warning")
        if [event.sequence for event in self.events] != list(range(1, len(self.events) + 1)):
            raise ValueError("workflow events must have consecutive sequence numbers")
        expected = [("workflow_started", None, WorkflowStatus.PENDING)]
        for stage, active in zip(self.stages, ACTIVE_STATUSES):
            if stage.status == "skipped":
                expected.append(("stage_skipped", stage.stage, WorkflowStatus.FAILED))
            else:
                expected.append(("stage_started", stage.stage, active))
                expected.append((
                    "stage_completed" if stage.status == "succeeded" else "stage_failed",
                    stage.stage, active if stage.status == "succeeded" else WorkflowStatus.FAILED,
                ))
        if self.status != WorkflowStatus.FAILED:
            expected.append(("editorial_outcome", None, self.status))
        expected.append(("workflow_terminated", None, self.status))
        if [(e.kind, e.stage, e.status) for e in self.events] != expected:
            raise ValueError("events must describe the actual stage lifecycle")
        return self
