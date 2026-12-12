"""StoryboardAgent: one provider call; deterministic validation and timing afterwards.

Lives beside the storyboard contracts (not in agents/) because it consumes Phase 3.1
narration manifests, whose package imports storage/workflows, which import agents.
"""

from datetime import datetime, timezone
import json
from typing import Annotated, Self
from uuid import UUID, uuid4

from pydantic import ConfigDict, Field, ValidationError, model_validator

from studioflow_ai.agents.prompts import STORYBOARD_SYSTEM_INSTRUCTIONS
from studioflow_ai.models import ContractModel, ResearchBrief, VideoScript
from studioflow_ai.narration.approval import script_sha256
from studioflow_ai.narration.contracts import NarrationManifest
from studioflow_ai.providers import (
    AIProvider, GenerationRequest, InvalidResponseError, ValidationIssue, parse_structured_response,
)

from .contracts import (
    COMPONENTS, ChannelStyle, StoryboardDraft, StoryboardResult,
)
from .timing import StoryboardTimingError, assemble_storyboard, review_flags


STORYBOARD_MAX_OUTPUT_TOKENS = 8192


class StoryboardInputError(ValueError):
    def __init__(self) -> None:
        super().__init__("Storyboard inputs are invalid or do not identify the same script and narration.")


class StoryboardRequest(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    workflow_id: UUID
    script: VideoScript
    research: ResearchBrief
    narration: NarrationManifest
    style: ChannelStyle = ChannelStyle()
    execution_id: UUID = Field(default_factory=uuid4)
    storyboard_id: UUID = Field(default_factory=uuid4)
    workflow_is_simulated: Annotated[bool, Field(strict=True)] | None
    input_is_synthetic: Annotated[bool, Field(strict=True)]

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        script, narration = self.script, self.narration
        if (narration.project_id, narration.workflow_id, narration.script_id,
                narration.script_revision) != (script.project_id, self.workflow_id, script.id, script.revision):
            raise ValueError("narration must belong to the same project, workflow, and script revision")
        if narration.script_sha256 != script_sha256(script):
            raise ValueError("narration was generated from a different script snapshot")
        if [(s.segment_id, s.sequence_order, s.narration_text) for s in narration.segments] != [
                (s.id, s.sequence_order, s.narration_text) for s in script.segments]:
            raise ValueError("narration segments must match the script verbatim")
        if self.research.id != script.research_brief_id or self.research.project_id != script.project_id:
            raise ValueError("research must be the script's brief")
        if narration.input_is_synthetic != self.input_is_synthetic or (
                narration.workflow_is_simulated != self.workflow_is_simulated):
            raise ValueError("upstream provenance labels must agree")
        return self


def build_prompt(request: StoryboardRequest) -> dict:
    """Task data for the model: everything except times it must not invent."""
    narration = {segment.segment_id: segment for segment in request.narration.segments}
    return {
        "task": {
            "project_id": str(request.script.project_id), "script_id": str(request.script.id),
            "script_revision": request.script.revision, "topic_title": request.script.title,
            "platform": "tiktok", "input_is_synthetic": request.input_is_synthetic,
            "narration_duration_seconds": request.narration.timing.measured_duration_seconds,
        },
        "channel_style": request.style.model_dump(mode="json", exclude={"schema_version"}),
        "component_vocabulary": [spec.model_dump(mode="json", exclude={"schema_version", "renderer_status"})
                                 for spec in COMPONENTS.values()],
        "script_segments": [{
            "segment_id": str(segment.id), "sequence_order": segment.sequence_order,
            "narration_text": segment.narration_text, "claim_ids": [str(c) for c in segment.claim_ids],
            "measured_speech_seconds": narration[segment.id].measured_duration_seconds,
        } for segment in request.script.segments],
        "research": request.research.model_dump(mode="json"),
    }


def build_generation_request(request: StoryboardRequest) -> GenerationRequest:
    return GenerationRequest(
        task="storyboard", system_instructions=STORYBOARD_SYSTEM_INSTRUCTIONS,
        user_prompt=json.dumps(build_prompt(request), ensure_ascii=False),
        max_output_tokens=STORYBOARD_MAX_OUTPUT_TOKENS,
        output_schema=StoryboardDraft.model_json_schema(),
    )


class StoryboardAgent:
    def __init__(self, provider: AIProvider) -> None:
        self._provider = provider

    def run(self, request: StoryboardRequest, *, spending_ledger_path: str | None = None) -> StoryboardResult:
        validated = None
        if isinstance(request, StoryboardRequest):
            try:
                validated = StoryboardRequest.model_validate(request.model_dump(warnings=False))
            except ValidationError:
                pass
        if validated is None:
            raise StoryboardInputError()
        request = validated

        response = self._provider.generate(build_generation_request(request))
        draft = parse_structured_response(response, StoryboardDraft)
        code = None
        try:
            storyboard = assemble_storyboard(
                draft, storyboard_id=request.storyboard_id, script=request.script,
                brief=request.research, manifest=request.narration, style=request.style,
            )
        except StoryboardTimingError as exc:
            code = exc.code
        except ValidationError:
            code = "storyboard_contract_violation"
        if code is not None:
            raise InvalidResponseError(issues=(ValidationIssue(("storyboard",), code),))

        simulated = bool(response.is_simulated or request.workflow_is_simulated
                         or request.narration.model.is_fake)
        notice = "Unreviewed storyboard draft; visuals not fact-checked, rendered, or approved."
        if simulated or request.input_is_synthetic:
            notice = "SIMULATED/SYNTHETIC STORYBOARD — UNSUITABLE FOR PUBLICATION. " + notice
        used = {beat.component for scene in storyboard.scenes for beat in scene.beats}
        return StoryboardResult(
            storyboard=storyboard, execution_id=request.execution_id,
            generated_at=datetime.now(timezone.utc), provider=response.provider,
            model=response.model, request_id=response.request_id, usage=response.usage,
            provider_is_simulated=response.is_simulated, is_simulated=simulated,
            input_is_synthetic=request.input_is_synthetic, spending_ledger_path=spending_ledger_path,
            review_flags=review_flags(storyboard, request.script, request.research),
            component_renderer_status={name: COMPONENTS[name].renderer_status for name in sorted(used)},
            notice=notice,
        )
