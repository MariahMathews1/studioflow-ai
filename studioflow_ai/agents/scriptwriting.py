"""One-call script drafting with research traceability and honest timing estimates."""

import json
import math
import re
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import ConfigDict, Field, ValidationError, model_validator

from studioflow_ai.models import (
    ContractModel,
    NonEmptyText,
    PositiveInteger,
    Seconds,
    VideoProject,
    VideoScript,
)
from studioflow_ai.providers import (
    AIProvider,
    GenerationRequest,
    InvalidResponseError,
    TokenUsage,
    ValidationIssue,
    parse_structured_response,
)

from .prompts import SCRIPTWRITING_SYSTEM_INSTRUCTIONS
from .research import ResearchResult


WordsPerMinute = Annotated[float, Field(gt=0, strict=True)]
DurationWarning = Literal[
    "outside_video_duration_range", "differs_from_target", "segment_estimates_disagree"
]


class ScriptwritingInputError(ValueError):
    def __init__(self) -> None:
        super().__init__("Scriptwriting input is invalid or lacks compatible research.")


class ScriptwritingRequest(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    project_id: UUID
    topic: NonEmptyText
    research: ResearchResult
    script_id: UUID = Field(default_factory=uuid4)
    revision: PositiveInteger = 1
    target_audience: NonEmptyText = "Curious general audience without engineering training"
    target_duration_seconds: Annotated[float, Field(ge=65, le=90, strict=True)] = 75.0
    editorial_angle: NonEmptyText | None = None
    tone: NonEmptyText | None = None
    words_per_minute: WordsPerMinute = 150.0

    @model_validator(mode="after")
    def validate_research(self) -> Self:
        brief = self.research.brief
        if brief.project_id != self.project_id:
            raise ValueError("research must belong to the requested project")
        sources = {source.id: source for source in brief.sources}
        if not brief.claims or not sources:
            raise ValueError("research requires claims and source evidence")
        for claim in brief.claims:
            if any(
                source_id not in sources or not sources[source_id].excerpts
                for source_id in claim.source_ids
            ):
                raise ValueError("research claims require sources with supplied excerpts")
        usage = self.research.usage
        if usage is not None and usage.is_simulated != self.research.is_simulated:
            raise ValueError("research usage and simulation labels must agree")
        return self


class ScriptwritingResult(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    script: VideoScript
    research: ResearchResult
    provider: NonEmptyText
    model: NonEmptyText
    request_id: NonEmptyText | None
    usage: TokenUsage | None
    provider_is_simulated: Annotated[bool, Field(strict=True)]
    is_simulated: Annotated[bool, Field(strict=True)]
    input_is_synthetic: Annotated[bool, Field(strict=True)]
    fact_check_status: Literal["not_fact_checked"] = "not_fact_checked"
    script_review_status: Literal["unreviewed"] = "unreviewed"
    narration_word_count: PositiveInteger
    words_per_minute: WordsPerMinute
    estimated_narration_duration_seconds: Seconds
    segment_estimated_duration_seconds: Seconds
    duration_warnings: tuple[DurationWarning, ...] = ()

    @model_validator(mode="after")
    def validate_provenance(self) -> Self:
        if self.is_simulated != (self.provider_is_simulated or self.research.is_simulated):
            raise ValueError("script simulation label must preserve upstream simulation")
        if self.input_is_synthetic != self.research.input_is_synthetic:
            raise ValueError("script synthetic label must preserve upstream provenance")
        if self.usage is not None and self.usage.is_simulated != self.provider_is_simulated:
            raise ValueError("script usage label must describe the generating provider")
        return self


class ScriptwritingAgent:
    def __init__(self, provider: AIProvider) -> None:
        self._provider = provider

    def run(self, request: ScriptwritingRequest) -> ScriptwritingResult:
        validated = None
        if isinstance(request, ScriptwritingRequest):
            try:
                # A bypassed nested type can make serialization warn with raw
                # research values. Suppress that display, then validate the data.
                validated = ScriptwritingRequest.model_validate(request.model_dump(warnings=False))
            except ValidationError:
                pass
        if validated is None:
            # Outside the handler: no raw research retained in exception context.
            raise ScriptwritingInputError()
        request = validated

        payload = {
            "task": request.model_dump(mode="json", exclude={"research"}),
            "research": request.research.model_dump(mode="json"),
        }
        response = self._provider.generate(GenerationRequest(
            task="scriptwriting",
            system_instructions=SCRIPTWRITING_SYSTEM_INSTRUCTIONS,
            user_prompt=json.dumps(payload, ensure_ascii=False),
            output_schema=VideoScript.model_json_schema(),
        ))
        script = parse_structured_response(response, VideoScript)
        if script.id != request.script_id or script.revision != request.revision:
            self._reject("revision_mismatch")
        if script.target_duration_seconds != request.target_duration_seconds:
            self._reject("target_duration_mismatch")

        compatible = True
        try:
            VideoProject(
                id=request.project_id,
                topic=request.topic,
                research_briefs=(request.research.brief,),
                scripts=(script,),
            )
        except ValidationError:
            compatible = False
        if not compatible:
            self._reject("research_relationship_mismatch")
        if not any(segment.claim_ids for segment in script.segments):
            self._reject("missing_claim_references")

        word_count = sum(
            len(re.findall(r"[^\W_]+(?:['’\-][^\W_]+)*", segment.narration_text))
            for segment in script.segments
        )
        estimated_seconds = word_count * 60 / request.words_per_minute
        segment_seconds = script.estimated_speech_duration_seconds
        if word_count == 0 or not all(map(math.isfinite, (estimated_seconds, segment_seconds))):
            self._reject("invalid_narration_estimate")
        warnings: list[DurationWarning] = []
        if not 65 <= estimated_seconds <= 90:
            warnings.append("outside_video_duration_range")
        if abs(estimated_seconds - request.target_duration_seconds) > 10:
            warnings.append("differs_from_target")
        if abs(estimated_seconds - segment_seconds) > 10:
            warnings.append("segment_estimates_disagree")

        simulated = response.is_simulated or request.research.is_simulated
        label = "SIMULATED SCRIPT" if simulated else "DRAFT SCRIPT"
        if request.research.input_is_synthetic:
            label += " / SYNTHETIC INPUT"
        # Label metadata, never insert warnings into spoken narration.
        script = VideoScript.model_validate({
            **script.model_dump(),
            "title": f"{label} — UNREVIEWED / NOT FACT-CHECKED. {script.title}",
        })
        return ScriptwritingResult(
            script=script,
            research=request.research,
            provider=response.provider,
            model=response.model,
            request_id=response.request_id,
            usage=response.usage,
            provider_is_simulated=response.is_simulated,
            is_simulated=simulated,
            input_is_synthetic=request.research.input_is_synthetic,
            narration_word_count=word_count,
            words_per_minute=request.words_per_minute,
            estimated_narration_duration_seconds=estimated_seconds,
            segment_estimated_duration_seconds=segment_seconds,
            duration_warnings=tuple(warnings),
        )

    @staticmethod
    def _reject(error_type: str) -> None:
        raise InvalidResponseError(issues=(ValidationIssue(("script",), error_type),))
