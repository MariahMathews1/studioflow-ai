"""A serial, deterministic in-memory content workflow; no retries or persistence."""

from datetime import datetime, timezone
import time
from typing import Protocol
from uuid import uuid4

from pydantic import ValidationError

from studioflow_ai.agents import (
    FactCheckingAgent, FactCheckingInputError, FactCheckingRequest, FactCheckingResult,
    ResearchAgent, ResearchInputError, ResearchRequest, ResearchResult,
    ScriptwritingAgent, ScriptwritingInputError, ScriptwritingRequest, ScriptwritingResult,
)
from studioflow_ai.providers import (
    AIProvider, AuthenticationError, GenerationRequest, GenerationResponse,
    InvalidResponseError, MockResponsesExhaustedError, ProviderError,
    ProviderTimeoutError, RateLimitError,
)

from .contracts import (
    ACTIVE_STATUSES, EVENT_MESSAGES, NEXT_ACTIONS, OUTCOME_STATUSES, STAGES, TRANSITIONS,
    FailureCode, StageExecution, WorkflowEvent, WorkflowFailure, WorkflowRequest,
    WorkflowResult, WorkflowStage, WorkflowStatus, WorkflowUsageSummary,
)


class WorkflowClock(Protocol):
    def now(self) -> datetime: ...
    def monotonic(self) -> float: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)

    def monotonic(self) -> float:
        return time.monotonic()


class WorkflowInputError(ValueError):
    def __init__(self) -> None:
        super().__init__("Workflow input is invalid or lacks supplied evidence.")


class WorkflowExecutionError(RuntimeError):
    """Unexpected bug: safe display/partial result, explicit private debug access."""

    def __init__(self, result: WorkflowResult, debug_exception: Exception) -> None:
        super().__init__("Unexpected workflow error; inspect the attached partial result.")
        self.result = result
        self.debug_exception = debug_exception  # Never serialized or logged automatically.


class _ObservedProvider:
    """Retain metadata before agent validation; never retain raw content/prompts."""

    def __init__(self, provider: AIProvider) -> None:
        self.provider = provider
        self.metadata: dict = {}

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        response = self.provider.generate(request)
        if not isinstance(response, GenerationResponse):
            raise TypeError("Provider must return GenerationResponse.")
        # Do not retain invalid metadata from validation-bypassing constructors.
        response = GenerationResponse.model_validate(response.model_dump(warnings=False))
        self.metadata = {
            "provider": response.provider, "model": response.model,
            "request_id": response.request_id, "usage": response.usage,
            "provider_is_simulated": response.is_simulated, "response_status": response.status,
        }
        return response


def _failure(error: Exception) -> WorkflowFailure:
    for error_type, code in (
        (AuthenticationError, FailureCode.AUTHENTICATION), (RateLimitError, FailureCode.RATE_LIMIT),
        (ProviderTimeoutError, FailureCode.TIMEOUT),
        (InvalidResponseError, FailureCode.INVALID_RESPONSE),
        (MockResponsesExhaustedError, FailureCode.MOCK_EXHAUSTED),
        (ProviderError, FailureCode.PROVIDER),
    ):
        if isinstance(error, error_type):
            return WorkflowFailure(code=code, retryable=bool(error.retryable))
    if isinstance(error, (ResearchInputError, ScriptwritingInputError, FactCheckingInputError)):
        return WorkflowFailure(code=FailureCode.AGENT_INPUT)
    return WorkflowFailure(code=FailureCode.UNEXPECTED)


class ContentWorkflow:
    def __init__(
        self, research_provider: AIProvider, scriptwriting_provider: AIProvider,
        factchecking_provider: AIProvider, *, clock: WorkflowClock | None = None,
    ) -> None:
        self._providers = (research_provider, scriptwriting_provider, factchecking_provider)
        self._clock = clock if clock is not None else SystemClock()

    def run(self, request: WorkflowRequest) -> WorkflowResult:
        validated = None
        if isinstance(request, WorkflowRequest):
            try:
                validated = WorkflowRequest.model_validate(request.model_dump(warnings=False))
            except ValidationError:
                pass
        if validated is None:
            raise WorkflowInputError()
        request = validated
        clock = self._clock
        workflow_id = uuid4()
        started = clock.now()
        start_tick = clock.monotonic()
        status = WorkflowStatus.PENDING
        stages: list[StageExecution] = []
        events: list[WorkflowEvent] = []
        latest = None
        research_result = None
        unexpected = None

        def transition(next_status: WorkflowStatus) -> None:
            nonlocal status
            if next_status not in TRANSITIONS.get(status, set()):
                raise RuntimeError("Invalid workflow state transition.")
            status = next_status

        def event(kind, stage=None) -> None:
            events.append(WorkflowEvent(
                sequence=len(events) + 1, kind=kind, stage=stage, timestamp=clock.now(),
                status=status, message=EVENT_MESSAGES[kind],
            ))

        event("workflow_started")
        for stage, active, provider in zip(STAGES, ACTIVE_STATUSES, self._providers):
            transition(active)
            event("stage_started", stage)
            stage_started = clock.now()
            stage_tick = clock.monotonic()
            observed = _ObservedProvider(provider)
            failure = None
            try:
                if stage == WorkflowStage.RESEARCH:
                    research_request = ResearchRequest.model_validate(request.model_dump(exclude={
                        "script_id", "script_revision", "editorial_angle", "tone",
                        "words_per_minute",
                    }))
                    candidate = ResearchAgent(observed).run(research_request)
                    if (not isinstance(candidate, ResearchResult)
                            or candidate.brief.project_id != request.project_id):
                        raise RuntimeError("Research worker returned an incompatible artifact.")
                    artifact_id = candidate.brief.id
                elif stage == WorkflowStage.SCRIPTWRITING:
                    candidate = ScriptwritingAgent(observed).run(ScriptwritingRequest(
                        project_id=request.project_id, topic=request.topic,
                        research=research_result,
                        script_id=request.script_id, revision=request.script_revision,
                        target_audience=request.target_audience,
                        target_duration_seconds=request.target_duration_seconds,
                        editorial_angle=request.editorial_angle, tone=request.tone,
                        words_per_minute=request.words_per_minute,
                    ))
                    if (not isinstance(candidate, ScriptwritingResult)
                            or candidate.research != research_result):
                        raise RuntimeError("Script worker replaced the research handoff.")
                    script = candidate.script
                    identity = (
                        script.project_id, script.id, script.revision,
                        script.target_duration_seconds,
                    )
                    if identity != (
                        request.project_id, request.script_id, request.script_revision,
                        request.target_duration_seconds,
                    ):
                        raise RuntimeError("Script worker returned an incompatible artifact.")
                    artifact_id = script.id
                else:
                    candidate = FactCheckingAgent(observed).run(FactCheckingRequest(
                        project_id=request.project_id, research=research_result,
                        scriptwriting=latest,
                        script_id=request.script_id, script_revision=request.script_revision,
                    ))
                    if (not isinstance(candidate, FactCheckingResult)
                            or candidate.request.scriptwriting != latest
                            or candidate.request.research != research_result):
                        raise RuntimeError("Fact checker replaced the script handoff.")
                    artifact_id = candidate.report.research_report.id
                if candidate.input_is_synthetic != request.input_is_synthetic:
                    raise RuntimeError("Worker changed synthetic provenance.")
                origin = (
                    candidate.is_simulated if isinstance(candidate, ResearchResult)
                    else candidate.provider_is_simulated
                )
                metadata = (
                    candidate.provider, candidate.model, candidate.request_id,
                    candidate.usage, origin,
                )
                if metadata != tuple(observed.metadata.get(key) for key in (
                    "provider", "model", "request_id", "usage", "provider_is_simulated",
                )):
                    raise RuntimeError("Worker metadata differs from the observed response.")
                completed_stage = StageExecution(
                    stage=stage, status="succeeded", artifact_id=artifact_id,
                    started_at=stage_started, completed_at=clock.now(),
                    elapsed_seconds=clock.monotonic() - stage_tick, **observed.metadata,
                )
            except (ProviderError, ResearchInputError, ScriptwritingInputError,
                    FactCheckingInputError) as error:
                failure = _failure(error)
            except Exception as error:
                failure = _failure(error)
                unexpected = error
            if failure is None:
                # Commit only a successfully returned, compatible artifact.
                stages.append(completed_stage)
                latest = candidate
                if stage == WorkflowStage.RESEARCH:
                    research_result = candidate
                event("stage_completed", stage)
                continue
            if failure is not None:
                transition(WorkflowStatus.FAILED)
                stages.append(StageExecution(
                    stage=stage, status="failed", failure=failure,
                    started_at=stage_started, completed_at=clock.now(),
                    elapsed_seconds=clock.monotonic() - stage_tick, **observed.metadata,
                ))
                event("stage_failed", stage)
                for skipped in STAGES[len(stages):]:
                    stages.append(StageExecution(stage=skipped, status="skipped"))
                    event("stage_skipped", skipped)
                break
        if status != WorkflowStatus.FAILED:
            transition(OUTCOME_STATUSES[latest.outcome])
            event("editorial_outcome")
        event("workflow_terminated")
        origins = [s.provider_is_simulated for s in stages if s.status != "skipped"]
        simulated = True if True in origins else (None if None in origins else False)
        notice = "Workflow execution ended; human review and approval are still required."
        if simulated or request.input_is_synthetic:
            notice = "SIMULATED OR SYNTHETIC WORKFLOW — UNSUITABLE FOR PUBLICATION."
        elif simulated is None:
            notice = "Workflow ended with unknown simulation provenance; no publication authorized."
        result = WorkflowResult(
            workflow_id=workflow_id, project_id=request.project_id, topic=request.topic,
            script_id=request.script_id, script_revision=request.script_revision, status=status,
            started_at=started, completed_at=clock.now(),
            elapsed_seconds=clock.monotonic() - start_tick,
            latest_artifact=latest, stages=tuple(stages), events=tuple(events),
            usage=WorkflowUsageSummary.from_stages(tuple(stages)),
            is_simulated=simulated, input_is_synthetic=request.input_is_synthetic,
            notice=notice, next_action=NEXT_ACTIONS[status],
        )
        # Raise outside handlers: printed exceptions retain no private context.
        if unexpected is not None:
            raise WorkflowExecutionError(result, unexpected)
        return result
