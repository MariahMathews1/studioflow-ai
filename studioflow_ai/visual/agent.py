"""VisualCompositionAgent: one typed generation; authoritative assembly and validation."""

from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import AwareDatetime, ConfigDict, Field, ValidationError, model_validator

from studioflow_ai.agents.prompts import VISUAL_COMPOSITION_SYSTEM_INSTRUCTIONS
from studioflow_ai.models import ContractModel, VideoProject
from studioflow_ai.narration.contracts import ApprovalRecord
from studioflow_ai.providers import AIProvider, GenerationRequest, InvalidResponseError, TokenUsage, ValidationIssue, parse_structured_response
from studioflow_ai.storyboard.agent import StoryboardRequest
from studioflow_ai.storyboard.contracts import BeatDraft, ChannelStyle, SceneDraft, StoryboardDraft, StoryboardResult
from studioflow_ai.storyboard.timing import assemble_storyboard

from .catalog import catalog_document
from .contracts import SceneComposition, StoryboardOutline, TitleText, VisualComposition, VisualModel
from .validation import outline_from_storyboard, validate_composition
from .warnings import CreativeWarning, creative_warnings
from .text_fit import LayoutAdjustment, fit_composition, validation_error


MAX_OUTPUT_TOKENS = 8192
EXAMPLES = Path(__file__).resolve().parents[2] / "contracts/visual/examples"


class VisualCompositionInputError(ValueError):
    def __init__(self) -> None:
        super().__init__("Visual composition inputs do not form one approved, matching storyboard/script/narration set.")


class VisualCompositionRequest(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    storyboard: StoryboardResult
    context: StoryboardRequest
    approval: ApprovalRecord
    execution_id: UUID = Field(default_factory=uuid4)

    @model_validator(mode="after")
    def validate_inputs(self) -> Self:
        board, context, approval = self.storyboard.storyboard, self.context, self.approval
        if (board.project_id, board.workflow_id, board.script_id, board.script_revision,
            board.script_sha256, board.narration_fingerprint, board.narration_sha256) != (
            context.script.project_id, context.workflow_id, context.script.id, context.script.revision,
            context.narration.script_sha256, context.narration.fingerprint, context.narration.narration_sha256,
        ):
            raise ValueError("storyboard identity mismatch")
        if (approval.workflow_id, approval.approval.project_id, approval.approval.script_id,
            approval.approval.script_revision, approval.script_sha256, approval.approval.id) != (
            board.workflow_id, board.project_id, board.script_id, board.script_revision,
            board.script_sha256, context.narration.approval_id,
        ):
            raise ValueError("approval identity mismatch")
        if (context.narration.approved_by, context.narration.approved_at) != (
            approval.approval.approved_by, approval.approval.approved_at,
        ):
            raise ValueError("approval snapshot mismatch")
        if board.id != context.storyboard_id:
            raise ValueError("storyboard ID mismatch")
        if board.style != context.style or context.style != ChannelStyle():
            raise ValueError("generic renderer requires the implemented channel tokens")
        if self.storyboard.input_is_synthetic != context.input_is_synthetic:
            raise ValueError("synthetic provenance mismatch")
        if (context.workflow_is_simulated or context.narration.model.is_fake) and not self.storyboard.is_simulated:
            raise ValueError("upstream simulation was erased")
        VideoProject(id=board.project_id, topic=context.script.title,
                     research_briefs=(context.research,), scripts=(context.script,))
        # Rebuild timing/references from the saved creative draft. This catches an
        # edited storyboard that retains its IDs but changes frames or narration cues.
        draft = StoryboardDraft(
            title=board.title, visual_summary=board.visual_summary,
            scenes=tuple(SceneDraft.model_validate({
                **scene.model_dump(include=set(SceneDraft.model_fields) - {"beats"}),
                "beats": [beat.model_dump(include=set(BeatDraft.model_fields)) for beat in scene.beats],
            }) for scene in board.scenes),
        )
        rebuilt = assemble_storyboard(draft, storyboard_id=board.id, script=context.script,
                                      brief=context.research, manifest=context.narration, style=context.style)
        if rebuilt != board:
            raise ValueError("saved storyboard differs from authoritative timing")
        return self


class CompositionDraft(VisualModel):
    """Only creative fields; all geometry/props reuse the existing visual contracts."""

    title: TitleText
    scenes: Annotated[tuple[SceneComposition, ...], Field(min_length=1, max_length=12)]


def output_schema(model=CompositionDraft) -> dict:
    schema = model.model_json_schema()
    component = schema["$defs"]["VisualElement"]["properties"]["component"]
    # The tags are distinct literal component types, so these branches are disjoint.
    # anyOf is equivalent to oneOf here; discriminator is only routing metadata.
    branches = component.pop("oneOf")
    tags = []
    for branch in branches:
        definition = schema["$defs"][branch["$ref"].rsplit("/", 1)[1]]
        tags.append(definition["properties"]["type"]["const"])
    if len(tags) != len(set(tags)) or set(tags) != set(catalog_document()["components"]):
        raise VisualCompositionInputError()
    component.pop("discriminator")
    component["anyOf"] = branches
    return schema


def relevant_examples(request: VisualCompositionRequest) -> list[dict]:
    wanted = {beat.component for scene in request.storyboard.storyboard.scenes for beat in scene.beats}
    candidates = []
    for path in sorted(EXAMPLES.glob("*.composition.json")):
        data = json.loads(path.read_text())
        outline = json.loads(path.with_name(path.name.replace(".composition", ".outline")).read_text())
        report = validate_composition(data, outline)
        if not report.ok:
            raise VisualCompositionInputError()
        types = {e.component.type for scene in report.composition.scenes for e in scene.elements}
        candidates.append((len(wanted & types), path.stem, report.composition))
    selected = sorted(candidates, key=lambda item: (-item[0], item[1]))[:2]
    return [{"notice": "SYNTHETIC TEST DATA: capabilities only, never factual evidence or identity to copy.",
             "title": composition.title,
             "scenes": composition.model_dump(mode="json", exclude_defaults=True)["scenes"]}
            for score, _, composition in selected if score]


def build_generation_request(request: VisualCompositionRequest) -> GenerationRequest:
    board, context = request.storyboard.storyboard, request.context
    catalog = deepcopy(catalog_document())
    # Props/types/bounds are already in the output schema; do not repeat that large
    # property table or ten examples. Keep every capability, operation and limitation.
    for entry in catalog["components"].values():
        entry.pop("properties")
        entry.pop("example")
    catalog.pop("element_properties")
    segments = {segment.id: segment for segment in context.script.segments}
    used_claims = {cid for scene in board.scenes for cid in scene.claim_ids}
    claims = [claim for claim in context.research.claims if claim.id in used_claims]
    sources = {sid for claim in claims for sid in claim.source_ids}
    payload = {
        "task": {"channel": "LogicFrame", "title": board.title, "visual_summary": board.visual_summary,
                 "input_is_synthetic": context.input_is_synthetic,
                 "output_contract": "Return title and scenes only. Never return identities, times or provenance."},
        "catalog": catalog,
        "channel_design": context.style.model_dump(mode="json", exclude={"schema_version"}),
        "scenes": [{
            "scene_id": scene.scene_id, "narration": segments[scene.segment_id].narration_text,
            "visual_description": scene.visual_description, "layout_preference": scene.layout,
            "transition_preference": scene.transition_in, "claim_ids": [str(cid) for cid in scene.claim_ids],
            "beats": [{**beat.model_dump(mode="json", include=set(BeatDraft.model_fields) | {"beat_id"}),
                       "authoritative_duration_frames": beat.end_frame - beat.start_frame} for beat in scene.beats],
        } for scene in board.scenes],
        "research_claims": [claim.model_dump(mode="json", exclude={"schema_version"}) for claim in claims],
        "supporting_evidence": [{"source_id": str(source.id), "excerpts": list(source.excerpts)}
                                for source in context.research.sources if source.id in sources],
        "validated_examples": relevant_examples(request),
    }
    return GenerationRequest(task="visual_composition", system_instructions=VISUAL_COMPOSITION_SYSTEM_INSTRUCTIONS,
                             user_prompt=json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                             max_output_tokens=MAX_OUTPUT_TOKENS, output_schema=output_schema())


class VisualCompositionResult(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    execution_id: UUID
    generated_at: AwareDatetime
    project_id: UUID
    workflow_id: UUID
    script_revision: int = Field(gt=0, strict=True)
    storyboard_execution_id: UUID
    approval_id: UUID
    composition: VisualComposition
    outline: StoryboardOutline
    provider: str
    model: str
    request_id: str | None
    usage: TokenUsage | None
    provider_is_simulated: bool = Field(strict=True)
    is_simulated: bool | None = Field(strict=True)
    input_is_synthetic: bool = Field(strict=True)
    spending_ledger_path: str | None = None
    budget_workflow_id: UUID | None = None
    validation_status: Literal["passed"] = "passed"
    validation_rule_codes: tuple[str, ...] = ()
    creative_warnings: tuple[CreativeWarning, ...] = ()
    layout_adjustments: tuple[LayoutAdjustment, ...] = ()
    human_review_status: Literal["pending"] = "pending"
    visual_fact_check_status: Literal["not_fact_checked"] = "not_fact_checked"
    publication_status: Literal["not_authorized"] = "not_authorized"

    @model_validator(mode="after")
    def validate_result(self) -> Self:
        if not validate_composition(self.composition.model_dump(mode="json"), self.outline).ok or self.validation_rule_codes:
            raise ValueError("saved composition must pass the full validator")
        if self.usage is not None and self.usage.is_simulated != self.provider_is_simulated:
            raise ValueError("usage origin mismatch")
        if self.provider_is_simulated and self.is_simulated is not True:
            raise ValueError("simulation erased")
        development = self.is_simulated is not False or self.input_is_synthetic
        if self.composition.is_synthetic_test_data != development:
            raise ValueError("composition must retain development provenance")
        if (self.spending_ledger_path is None) != (self.budget_workflow_id is None):
            raise ValueError("spending association incomplete")
        if self.budget_workflow_id is not None and self.budget_workflow_id != self.execution_id:
            raise ValueError("budget must be bound to execution")
        return self


class VisualCompositionAgent:
    def __init__(self, provider: AIProvider) -> None:
        self._provider = provider

    def run(self, request: VisualCompositionRequest, *, spending_ledger_path: str | None = None) -> VisualCompositionResult:
        validated = None
        if isinstance(request, VisualCompositionRequest):
            try:
                validated = VisualCompositionRequest.model_validate_json(request.model_dump_json(warnings=False))
            except (ValidationError, ValueError):
                pass
        if validated is None:
            raise VisualCompositionInputError()
        request = validated
        response = self._provider.generate(build_generation_request(request))
        error = None
        try:
            draft = parse_structured_response(response, CompositionDraft)
        except InvalidResponseError as exc:
            codes = {"unknown_component" if issue.error_type in {"union_tag_invalid", "union_tag_not_found"} else "schema"
                     for issue in exc.issues} or {"schema"}
            error = InvalidResponseError(issues=tuple(ValidationIssue(("composition",), code) for code in sorted(codes)))
        if error is not None:
            raise error
        upstream = request.context
        simulated = combined_simulation(request, response.is_simulated)
        development = simulated is not False or upstream.input_is_synthetic
        outline = outline_from_storyboard(request.storyboard.storyboard)
        data = {
            "composition_schema": "studioflow.visual-composition.v1", "catalog_version": "1.0",
            "composition_id": f"vc-{request.execution_id}", "identity": outline.identity.model_dump(mode="json"),
            "is_synthetic_test_data": development,
            "notice": ("SYNTHETIC TEST DATA: simulated, synthetic or unknown provenance. UNSUITABLE FOR PUBLICATION."
                       if development else "Unreviewed visual draft. Not fact-checked or authorized for publication."),
            **draft.model_dump(mode="json"),
        }
        report, adjustments = fit_composition(data, outline)
        if not report.ok:
            raise validation_error(report, adjustments)
        board = request.storyboard.storyboard
        return VisualCompositionResult(
            execution_id=request.execution_id, generated_at=datetime.now(timezone.utc),
            project_id=board.project_id, workflow_id=board.workflow_id, script_revision=board.script_revision,
            storyboard_execution_id=request.storyboard.execution_id, approval_id=request.approval.approval.id,
            composition=report.composition, outline=outline, provider=response.provider, model=response.model,
            request_id=response.request_id, usage=response.usage, provider_is_simulated=response.is_simulated,
            is_simulated=simulated, input_is_synthetic=upstream.input_is_synthetic,
            spending_ledger_path=spending_ledger_path,
            budget_workflow_id=request.execution_id if spending_ledger_path else None,
            creative_warnings=creative_warnings(report.composition, request),
            layout_adjustments=adjustments,
        )


def combined_simulation(request: VisualCompositionRequest, provider_simulated: bool) -> bool | None:
    return (True if provider_simulated or request.storyboard.is_simulated
            or request.context.workflow_is_simulated or request.context.narration.model.is_fake
            else None if request.context.workflow_is_simulated is None else False)
