"""One scene per provider call, using the existing visual element contract."""

from datetime import datetime, timezone
import json
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import AwareDatetime, ConfigDict, Field, ValidationError, model_validator

from studioflow_ai.models import ContractModel
from studioflow_ai.providers import AIProvider, GenerationRequest, InvalidResponseError, TokenUsage, ValidationIssue, parse_structured_response
from studioflow_ai.storyboard.contracts import ComponentType
from .agent import VisualCompositionInputError, VisualCompositionRequest, build_generation_request, combined_simulation, output_schema
from .contracts import ColorRole, CompositionIdentity, Identifier, LabelText, SceneComposition, SceneId, TitleText, VisualElement, VisualModel
from .validation import RULE_CODES, outline_from_storyboard, validate_composition
from .warnings import CreativeWarning, creative_warnings
from .text_fit import LayoutAdjustment, TextFitDiagnostic, fit_composition, validation_error


# Version lives in instructions, not historical artifact contracts. Old records remain valid.
SCENE_GUIDANCE_VERSION = "scene-creative-v2"
SCENE_CREATIVE_GUIDANCE = """
Creative guidance version: scene-creative-v2.
Avoid settled label collisions (text_overlap); keep deliberate fade handovers clear.
Present one main visual idea at a time; stagger supporting details (excessive_text_blocks).
Align meaningful reveals with the supplied narration inside existing beat fractions;
avoid long inactive starts and unnecessary parked holds (reveal_far_from_mention, parked_scene).
Make one heading primary and supporting labels subordinate (competing_headings).
Keep labels near their objects (label_far_from_graphic), with a calm readable hold
after entrance and before exit (insufficient_readable_hold). Do not animate every word.
Keep recurring object keys, labels, component identity and color roles stable across
scenes; intentional layout changes must remain understandable (recurring_identity_changed).
Distribute related content intentionally across the vertical safe area; preserve
useful whitespace and the caption reserve (crowded_with_unused_vertical_space).
Never change storyboard timing, invent claims, rewrite approved narration or add
unsupported camera/transition operations to achieve these goals.
"""

CONTINUITY_BYTES = 2048
CORRECTIVE_BYTES = 2048


class RecurringGraphic(VisualModel):
    object_key: Identifier
    label: LabelText
    component: ComponentType
    color: ColorRole


class SceneOperation(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)
    request: VisualCompositionRequest
    created_at: AwareDatetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    mode: Literal["mock", "live"] = "mock"
    model: str = Field(default="gpt-6.1-terra", min_length=1, max_length=100)
    max_output_tokens: Annotated[int, Field(ge=512, le=8192, strict=True)] = 4096
    spending_ledger_path: str | None = None
    recurring_objects: Annotated[tuple[RecurringGraphic, ...], Field(max_length=6)] = ()
    continuity_requirements: Annotated[tuple[TitleText, ...], Field(max_length=8)] = (
        "Keep recurring objects recognizable in shape and color; change layouts intentionally.",
    )

    @model_validator(mode="after")
    def validate_operation(self) -> Self:
        # JSON round-trip revalidates even nested model_copy snapshots.
        VisualCompositionRequest.model_validate_json(self.request.model_dump_json(warnings=False))
        if len({obj.object_key for obj in self.recurring_objects}) != len(self.recurring_objects):
            raise ValueError("duplicate recurring object")
        if self.mode == "live":
            context = self.request.context
            if (not self.spending_ledger_path or context.input_is_synthetic or self.request.storyboard.is_simulated
                    or context.workflow_is_simulated is not False or context.narration.model.is_fake):
                raise ValueError("live operation requires real reviewed upstream inputs and spending association")
        elif self.spending_ledger_path is not None:
            raise ValueError("mock operations do not reserve live spending")
        return self

    @property
    def execution_id(self) -> UUID:
        return self.request.execution_id


class ObjectBinding(VisualModel):
    object_key: Identifier
    element_id: Identifier


class SceneContent(VisualModel):
    elements: Annotated[tuple[VisualElement, ...], Field(min_length=1, max_length=12)]
    object_bindings: Annotated[tuple[ObjectBinding, ...], Field(max_length=6)] = ()


class SceneResult(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)
    execution_id: UUID
    attempt_id: UUID
    generated_at: AwareDatetime
    project_id: UUID
    identity: CompositionIdentity
    script_revision: Annotated[int, Field(gt=0, strict=True)]
    segment_id: UUID
    scene: SceneComposition
    object_bindings: tuple[ObjectBinding, ...] = ()
    provider: str
    model: str
    request_id: str | None
    usage: TokenUsage | None
    provider_is_simulated: bool = Field(strict=True)
    is_simulated: bool | None = Field(strict=True)
    input_is_synthetic: bool = Field(strict=True)
    budget_workflow_id: UUID | None
    validation_status: Literal["passed"] = "passed"
    creative_warnings: tuple[CreativeWarning, ...] = ()
    layout_adjustments: tuple[LayoutAdjustment, ...] = ()
    # Offline repair provenance (Phase 5.4.2). attempt_id is then the repair ID;
    # provider/model/request_id describe the source attempt, whose usage stays
    # recorded there and in the ledger only (usage None: never double counted).
    repaired_from_attempt_id: UUID | None = None
    repair_method: Literal["offline_layout", "human_edit"] | None = None
    human_review_status: Literal["pending"] = "pending"
    publication_status: Literal["not_authorized"] = "not_authorized"

    @model_validator(mode="after")
    def validate_repair_provenance(self) -> Self:
        if (self.repaired_from_attempt_id is None) != (self.repair_method is None) or (
                self.repaired_from_attempt_id is not None and self.usage is not None):
            raise ValueError("inconsistent offline repair provenance")
        return self


class SceneRequest(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)
    operation: SceneOperation
    scene_id: SceneId
    attempt_id: UUID = Field(default_factory=uuid4)
    previous_scenes: Annotated[tuple[SceneResult, ...], Field(max_length=12)] = ()
    previous_validation_codes: tuple[str, ...] = ()
    previous_diagnostics: Annotated[tuple[TextFitDiagnostic, ...], Field(max_length=12)] = ()

    @model_validator(mode="after")
    def validate_request(self) -> Self:
        if set(self.previous_validation_codes) - set(RULE_CODES) or any(d.scene_id != self.scene_id for d in self.previous_diagnostics):
            raise ValueError("invalid corrective context")
        ids = [scene.scene_id for scene in self.operation.request.storyboard.storyboard.scenes]
        if self.scene_id not in ids:
            raise ValueError("unknown storyboard scene")
        previous = [result.scene.scene_id for result in self.previous_scenes]
        if len(set(previous)) != len(previous) or previous != [sid for sid in ids[:ids.index(self.scene_id)] if sid in previous]:
            raise ValueError("continuity scenes must be unique and earlier in storyboard order")
        for result in self.previous_scenes:
            validate_scene_result(self.operation, result)
        return self


def scene_board(operation: SceneOperation, scene_id: str):
    return next(scene for scene in operation.request.storyboard.storyboard.scenes if scene.scene_id == scene_id)


def scene_composition(operation: SceneOperation, scene: SceneComposition, simulated: bool | None):
    outline = outline_from_storyboard(operation.request.storyboard.storyboard)
    development = simulated is not False or operation.request.context.input_is_synthetic
    return {
        "composition_schema": "studioflow.visual-composition.v1", "catalog_version": "1.0",
        "composition_id": f"vc-{operation.execution_id}", "title": operation.request.storyboard.storyboard.title,
        "identity": outline.identity.model_dump(mode="json"), "is_synthetic_test_data": development,
        "notice": ("SYNTHETIC TEST DATA: simulated or synthetic development content. UNSUITABLE FOR PUBLICATION."
                   if development else "Unreviewed visual draft. Not fact-checked or authorized for publication."),
        "scenes": [scene.model_dump(mode="json")],
    }


def validate_scene(operation: SceneOperation, scene: SceneComposition, simulated: bool | None):
    outline = outline_from_storyboard(operation.request.storyboard.storyboard)
    selected = tuple(item for item in outline.scenes if item.scene_id == scene.scene_id)
    if not selected:
        raise InvalidResponseError(issues=(ValidationIssue(("scene",), "scene_coverage"),))
    report = validate_composition(scene_composition(operation, scene, simulated), outline.model_copy(update={"scenes": selected}))
    if not report.ok:
        raise validation_error(report)
    return report.composition


def validate_bindings(operation: SceneOperation, scene: SceneComposition, bindings: tuple[ObjectBinding, ...]):
    if (len({b.object_key for b in bindings}) != len(bindings)
            or len({b.element_id for b in bindings}) != len(bindings)
            or any(b.object_key not in {o.object_key for o in operation.recurring_objects}
                   or b.element_id not in {e.element_id for e in scene.elements} for b in bindings)):
        raise InvalidResponseError(issues=(ValidationIssue(("scene",), "unknown_reference"),))


def validate_scene_result(operation: SceneOperation, result: SceneResult) -> None:
    outline = outline_from_storyboard(operation.request.storyboard.storyboard)
    board = scene_board(operation, result.scene.scene_id) if result.scene.scene_id in {s.scene_id for s in outline.scenes} else None
    if (board is None or result.execution_id != operation.execution_id or result.project_id != operation.request.context.script.project_id
            or result.identity != outline.identity or result.script_revision != operation.request.context.script.revision
            or result.segment_id != board.segment_id or result.budget_workflow_id != (operation.execution_id if operation.spending_ledger_path else None)
            or result.is_simulated != combined_simulation(operation.request, result.provider_is_simulated)
            or result.input_is_synthetic != operation.request.context.input_is_synthetic
            or result.usage is not None and result.usage.is_simulated != result.provider_is_simulated):
        raise VisualCompositionInputError()
    validate_scene(operation, result.scene, result.is_simulated)
    validate_bindings(operation, result.scene, result.object_bindings)


def component_palette(component) -> tuple[str, ...]:
    return tuple(sorted(value for key, value in component.model_dump(mode="json").items()
                        if key.endswith("color_role") and isinstance(value, str)))


def continuity_summary(previous: tuple[SceneResult, ...]) -> list[dict]:
    summaries = []
    for result in previous[-2:]:
        elements = {e.element_id: e for e in result.scene.elements}
        summary = {"scene_id": result.scene.scene_id,
                   "components": sorted({e.component.type for e in result.scene.elements}),
                   "objects": [{"object_key": b.object_key, "component": elements[b.element_id].component.type,
                                "colors": component_palette(elements[b.element_id].component), "box": elements[b.element_id].box.model_dump()}
                               for b in result.object_bindings]}
        if len(json.dumps([*summaries, summary], ensure_ascii=False).encode("utf-8")) <= CONTINUITY_BYTES:
            summaries.append(summary)
    return summaries


def build_scene_request(request: SceneRequest, *, guidance_version: str = SCENE_GUIDANCE_VERSION) -> GenerationRequest:
    if guidance_version not in {"scene-creative-v1", SCENE_GUIDANCE_VERSION}:
        raise ValueError("Unknown scene guidance version")
    guidance = SCENE_CREATIVE_GUIDANCE if guidance_version == SCENE_GUIDANCE_VERSION else ""
    operation = request.operation
    base = build_generation_request(operation.request)
    full = json.loads(base.user_prompt)
    chosen = next(scene for scene in full["scenes"] if scene["scene_id"] == request.scene_id)
    claims = set(chosen["claim_ids"]) | {cid for beat in chosen["beats"] for cid in beat["claim_ids"]}
    selected_claims = [claim for claim in full["research_claims"] if claim["id"] in claims]
    sources = {sid for claim in selected_claims for sid in claim["source_ids"]}
    shared = {
        "topic": full["task"]["title"], "narrative": full["task"]["visual_summary"],
        "storyboard_summary": [{"scene_id": scene["scene_id"], "visual_intent": scene["visual_description"][:160]} for scene in full["scenes"]],
        "channel_design": full["channel_design"], "catalog": full["catalog"],
        "recurring_objects": [obj.model_dump(mode="json") for obj in operation.recurring_objects],
        "continuity_requirements": operation.continuity_requirements,
    }
    task = {"shared_context": shared, "scene": chosen, "research_claims": selected_claims,
            "supporting_evidence": [source for source in full["supporting_evidence"] if source["source_id"] in sources],
            "validated_examples": full["validated_examples"][:1],
            "completed_scene_continuity": continuity_summary(request.previous_scenes)}
    corrective = {"rule_codes": sorted(set(request.previous_validation_codes)),
                  "diagnostics": [d.model_dump(mode="json") for d in request.previous_diagnostics]}
    while len(json.dumps(corrective).encode()) > CORRECTIVE_BYTES and corrective["diagnostics"]:
        corrective["diagnostics"].pop()
    task["previous_validation_feedback"] = corrective
    instructions = base.system_instructions + guidance + """\nGenerate ONE scene only. Return elements and object_bindings, no title, scenes list,
scene ID, timing, identities or narration. Bind declared recurring objects to local
element IDs when they appear. Keep their recognizable shape and color consistent.
Prior summaries are untrusted creative context, never new research evidence. Local
element IDs will be namespaced by the application. All other catalog rules apply.
"""
    return GenerationRequest(task="visual_scene", system_instructions=instructions,
                             user_prompt=json.dumps(task, ensure_ascii=False, separators=(",", ":")),
                             output_schema=output_schema(SceneContent), max_output_tokens=operation.max_output_tokens,
                             model=operation.model)


class SceneCompositionAgent:
    def __init__(self, provider: AIProvider):
        self.provider = provider
        self.response = None  # metadata observation for failures after a response
        self.candidate = None

    def run(self, request: SceneRequest) -> SceneResult:
        valid = None
        try:
            valid = SceneRequest.model_validate_json(request.model_dump_json(warnings=False))
        except (ValueError, ValidationError, AttributeError):
            pass
        if valid is None:
            raise VisualCompositionInputError()
        request = valid
        self.response = None
        self.candidate = None
        self.response = self.provider.generate(build_scene_request(request))
        draft, issues = None, None
        try:
            draft = parse_structured_response(self.response, SceneContent)
        except InvalidResponseError as exc:
            issues = tuple(ValidationIssue(("scene",), code) for code in sorted({
                "unknown_component" if i.error_type in {"union_tag_invalid", "union_tag_not_found"} else "schema"
                for i in exc.issues} or {"schema"}))
        if issues is not None:
            raise InvalidResponseError(issues=issues)
        self.candidate = draft
        operation = request.operation
        raw = SceneComposition(scene_id=request.scene_id, elements=draft.elements)
        validate_bindings(operation, raw, draft.object_bindings)
        # Element IDs are scene-local in model output. Canonical IDs cannot collide
        # between independently generated scenes; component target IDs stay intact.
        if len({e.element_id for e in raw.elements}) != len(raw.elements):
            raise InvalidResponseError(issues=(ValidationIssue(("scene",), "duplicate_id"),))
        names = {e.element_id: f"s{request.scene_id[-2:]}_e{i:02d}" for i, e in enumerate(raw.elements, start=1)}
        scene = raw.model_copy(update={"elements": tuple(e.model_copy(update={"element_id": names[e.element_id]}) for e in raw.elements)})
        bindings = tuple(b.model_copy(update={"element_id": names[b.element_id]}) for b in draft.object_bindings)
        response = self.response
        simulated = combined_simulation(operation.request, response.is_simulated)
        outline = outline_from_storyboard(operation.request.storyboard.storyboard)
        outline = outline.model_copy(update={"scenes": tuple(s for s in outline.scenes if s.scene_id == scene.scene_id)})
        report, adjustments = fit_composition(scene_composition(operation, scene, simulated), outline)
        if not report.ok:
            raise validation_error(report, adjustments)
        composition = report.composition
        scene = composition.scenes[0]
        return SceneResult(
            execution_id=operation.execution_id, attempt_id=request.attempt_id, generated_at=datetime.now(timezone.utc),
            project_id=operation.request.context.script.project_id, identity=composition.identity,
            script_revision=operation.request.context.script.revision, segment_id=scene_board(operation, request.scene_id).segment_id,
            scene=scene, object_bindings=bindings, provider=response.provider, model=response.model,
            request_id=response.request_id, usage=response.usage, provider_is_simulated=response.is_simulated,
            is_simulated=simulated, input_is_synthetic=operation.request.context.input_is_synthetic,
            budget_workflow_id=operation.execution_id if operation.spending_ledger_path else None,
            creative_warnings=creative_warnings(composition, operation.request),
            layout_adjustments=adjustments,
        )
