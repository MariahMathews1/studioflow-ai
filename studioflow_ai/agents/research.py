"""One provider call to extract research, with deterministic provenance checks."""

import json
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import ConfigDict, Field, ValidationError, model_validator

from studioflow_ai.models import ContractModel, NonEmptyText, ResearchBrief, Source
from studioflow_ai.providers import (
    AIProvider,
    GenerationRequest,
    InvalidResponseError,
    TokenUsage,
    ValidationIssue,
    parse_structured_response,
)

from .prompts import RESEARCH_SYSTEM_INSTRUCTIONS


class ResearchInputError(ValueError):
    """Safe execution-boundary error; no raw input or validation context."""

    def __init__(self) -> None:
        super().__init__("Research input is invalid or lacks supplied supporting excerpts.")


ContentCategory = Literal["technology", "science", "computing", "robotics", "engineering"]


class ResearchRequest(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    project_id: UUID
    topic: NonEmptyText
    content_category: ContentCategory | None = None
    target_audience: NonEmptyText = "Curious general audience without engineering training"
    target_duration_seconds: Annotated[float, Field(ge=65, le=90, strict=True)] = 75.0
    research_focus: tuple[NonEmptyText, ...] = ()
    sources: tuple[Source, ...] = Field(min_length=1)
    input_is_synthetic: Annotated[bool, Field(strict=True)] = False

    @model_validator(mode="after")
    def validate_source_material(self) -> Self:
        ids = [source.id for source in self.sources]
        if len(ids) != len(set(ids)):
            raise ValueError("supplied source IDs must be unique")
        if not any(source.excerpts for source in self.sources):
            raise ValueError("at least one supplied source must contain supporting excerpts")
        return self


class ResearchResult(ContractModel):
    """Research plus safe execution metadata; contains no raw prompt/response."""

    model_config = ConfigDict(hide_input_in_errors=True)

    brief: ResearchBrief
    provider: NonEmptyText
    model: NonEmptyText
    request_id: NonEmptyText | None
    usage: TokenUsage | None
    is_simulated: Annotated[bool, Field(strict=True)]
    input_is_synthetic: Annotated[bool, Field(strict=True)]
    fact_check_status: Literal["not_fact_checked"] = "not_fact_checked"


class ResearchAgent:
    def __init__(self, provider: AIProvider) -> None:
        self._provider = provider

    def run(self, request: ResearchRequest) -> ResearchResult:
        """Validate, generate once, parse, and reject any ungrounded source records."""
        # Revalidate a snapshot: model_copy/update can otherwise bypass validators.
        validated = None
        if isinstance(request, ResearchRequest):
            try:
                validated = ResearchRequest.model_validate(request.model_dump())
            except ValidationError:
                pass
        # Raise outside the handler to retain no sensitive exception context.
        if validated is None:
            raise ResearchInputError()
        request = validated

        task_data = request.model_dump(mode="json", exclude={"sources"})
        payload = {
            "task": task_data,
            "source_records": [
                source.model_dump(mode="json", exclude={"excerpts"})
                for source in request.sources
            ],
            "supplied_evidence": [
                {"source_id": str(source.id), "excerpts": list(source.excerpts)}
                for source in request.sources
                if source.excerpts
            ],
        }
        generation = GenerationRequest(
            task="research",
            system_instructions=RESEARCH_SYSTEM_INSTRUCTIONS,
            user_prompt=json.dumps(payload, ensure_ascii=False),
            output_schema=ResearchBrief.model_json_schema(),
        )
        response = self._provider.generate(generation)
        brief = parse_structured_response(response, ResearchBrief)
        self._validate_grounding(request, brief)

        # Keep provenance labels even when someone serializes the brief alone.
        label = "UNVERIFIED RESEARCH"
        if response.is_simulated:
            label = "SIMULATED RESEARCH"
        if request.input_is_synthetic:
            label += " / SYNTHETIC INPUT"
        brief = ResearchBrief.model_validate({
            **brief.model_dump(),
            "summary": f"{label} — NOT FACT-CHECKED. {brief.summary}",
        })
        return ResearchResult(
            brief=brief,
            provider=response.provider,
            model=response.model,
            request_id=response.request_id,
            usage=response.usage,
            is_simulated=response.is_simulated,
            input_is_synthetic=request.input_is_synthetic,
        )

    @staticmethod
    def _validate_grounding(request: ResearchRequest, brief: ResearchBrief) -> None:
        def reject(location: str, error_type: str) -> None:
            raise InvalidResponseError(issues=(ValidationIssue((location,), error_type),))

        if brief.project_id != request.project_id:
            reject("project_id", "project_mismatch")
        supplied = {source.id: source for source in request.sources}
        for source in brief.sources:
            if source.id not in supplied:
                reject("sources", "unknown_source")
            if source != supplied[source.id]:
                reject("sources", "source_mismatch")
        for claim in brief.claims:
            for source_id in claim.source_ids:
                # ResearchBrief already checks references against its own sources.
                if source_id not in supplied:
                    reject("claims", "unknown_source")
                if not supplied[source_id].excerpts:
                    reject("claims", "missing_evidence")
