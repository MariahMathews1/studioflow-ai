"""Visual composition contracts (Phase 5.1): the authoritative, structural schema.

A VisualComposition places configured instances of the ten storyboard component
types on the 1080 x 1920 canvas, scene by scene. It carries NO frame numbers or
seconds: every animation step is a fraction (0..1) of a storyboard beat, so the
approved narration and storyboard timing stay authoritative.

These Pydantic models are the single source of truth. scripts/export_visual_contracts.py
derives the JSON Schema, the component catalog and the renderer's generated Zod schema
from them. The models check structure only (types, ranges, closed objects, safe
text). Cross-field rules (geometry, safe areas, text fit, animation order, storyboard
coverage, identity, claims) live in validation.py, with the same rule codes in the
renderer (renderer/src/composition/validate.ts).
"""

from typing import Annotated, Literal, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from studioflow_ai.storyboard.contracts import ComponentType


COMPOSITION_SCHEMA = "studioflow.visual-composition.v1"
CATALOG_VERSION = "1.0"

# No markup, template, escape or control characters; no leading/trailing whitespace.
# URL-like and script-scheme text is rejected separately by the validator (unsafe_text).
SAFE_TEXT_PATTERN = r"^[^\s<>{}`\\](?:[^<>{}`\\\x00-\x1F\x7F]*[^\s<>{}`\\])?$"
TOKEN_PATTERN = r"^[^\s<>{}`\\\x7F]+$"
IDENTIFIER_PATTERN = r"^[a-z][a-z0-9_]{0,31}$"
TARGET_PATTERN = r"^[A-Za-z0-9_]{1,32}$"


class VisualModel(BaseModel):
    """Closed, immutable, finite. Whitespace is not stripped: Python and Zod see the same text."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False, hide_input_in_errors=True)


def _text(max_length: int) -> type[str]:
    return Annotated[str, Field(min_length=1, max_length=max_length, pattern=SAFE_TEXT_PATTERN)]  # type: ignore[return-value]


HeadlineText = _text(42)
LabelText = _text(32)
AxisText = _text(12)
StageLabel = _text(24)
TitleText = _text(120)
NoticeText = _text(400)
CodeTokenText = Annotated[str, Field(min_length=1, max_length=16, pattern=TOKEN_PATTERN)]
Identifier = Annotated[str, Field(pattern=IDENTIFIER_PATTERN)]
TargetKey = Annotated[str, Field(pattern=TARGET_PATTERN)]
SceneId = Annotated[str, Field(pattern=r"^scene-\d{2}$")]
BeatId = Annotated[str, Field(pattern=r"^scene-\d{2}-beat-\d{2}$")]
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Fingerprint = Annotated[str, Field(pattern=r"^[0-9a-f]{16}$")]
Unit = Annotated[float, Field(ge=0, le=1, strict=True)]
UnitSpan = Annotated[float, Field(gt=0, le=1, strict=True)]
Coordinate = Annotated[int, Field(ge=0, le=1920, strict=True)]
Length = Annotated[int, Field(ge=1, le=1920, strict=True)]
Flag = Annotated[bool, Field(strict=True)]


def _int(lo: int, hi: int) -> type[int]:
    return Annotated[int, Field(ge=lo, le=hi, strict=True)]  # type: ignore[return-value]


ColorRole = Literal["primary", "secondary", "accent", "text", "muted"]
StrokeRole = Literal["primary", "secondary", "accent"]
TextStyle = Literal["display", "heading", "body"]
Easing = Literal["linear", "in_out_cubic", "out_cubic", "in_cubic", "out_quad", "in_out_sine", "out_back"]
AnimationOperation = Literal[
    "enter", "exit", "trace", "move_along_path", "highlight", "connect", "reveal_labels", "type", "build",
    "explode", "emphasize",
]


# ------------------------------------------------------------------- geometry

class Box(VisualModel):
    """The element's layout box in canvas pixels (origin top-left)."""

    x: Coordinate
    y: Coordinate
    width: Length
    height: Length


class UnitPoint(VisualModel):
    """A point in the element box's unit space: (0, 0) top-left, (1, 1) bottom-right."""

    x: Unit
    y: Unit


class UnitRect(VisualModel):
    x: Unit
    y: Unit
    width: UnitSpan
    height: UnitSpan


Polyline = Annotated[tuple[UnitPoint, ...], Field(min_length=2, max_length=64)]


# ------------------------------------------------------------ component props

class AnimatedTextProps(VisualModel):
    type: Literal["animated_text"]
    text: HeadlineText = Field(description="Short headline; words rise in one by one.")
    text_style: TextStyle = "display"
    align: Literal["center", "left"] = "center"
    emphasis_word: _int(0, 20) | None = Field(None, description="Index of the cyan emphasis word; null for none.")


class GridPoint(VisualModel):
    point_id: Identifier
    at: UnitPoint
    label: LabelText | None = None


class AxisLabels(VisualModel):
    """Short axis names drawn just outside the grid's bottom-right and top-left corners."""

    x: AxisText
    y: AxisText


class CoordinateGridProps(VisualModel):
    type: Literal["coordinate_grid"]
    cell_px: _int(20, 240) = Field(description="Square cell size; must divide the box width and height.")
    major_every: _int(0, 12) = Field(0, description="Every nth line is drawn heavier; 0 for none.")
    axes: AxisLabels | None = None
    points: Annotated[tuple[GridPoint, ...], Field(max_length=12)] = ()


class MovingObjectProps(VisualModel):
    type: Literal["moving_object"]
    path: Annotated[tuple[UnitPoint, ...], Field(min_length=1, max_length=64)] = Field(
        description="Route in unit space; the marker sits on the first point until it moves.")
    closed: Flag = False
    color_role: StrokeRole = "accent"
    radius_px: _int(8, 40) = 15


class PathTracingProps(VisualModel):
    type: Literal["path_tracing"]
    points: Polyline
    closed: Flag = False
    color_role: StrokeRole = "primary"
    stroke_px: _int(2, 24) = 9
    ghost_opacity: Unit = Field(0.0, description="Opacity of a faint dashed preview of the whole path.")


class LayerStackProps(VisualModel):
    type: Literal["layer_stack"]
    profile: Annotated[tuple[Annotated[float, Field(ge=0.05, le=1, strict=True)], ...],
                       Field(min_length=2, max_length=33)] = Field(
        description="Radius samples bottom to top, as fractions of half the box width.")
    layer_count: _int(2, 24)
    gap_px: _int(0, 40) = Field(0, description="Separation reached by the explode operation.")


class DiagramPart(VisualModel):
    part_id: Identifier
    kind: Literal["node", "motor", "timing_ticks"]
    rect: UnitRect
    label: StageLabel | None = None


class Connection(VisualModel):
    from_id: Identifier
    to_id: Identifier


class Callout(VisualModel):
    text: LabelText
    at: UnitPoint
    tone: Literal["neutral", "cyan", "amber", "source"] = "neutral"


class TechnicalDiagramProps(VisualModel):
    type: Literal["technical_diagram"]
    title: LabelText | None = None
    gizmo: Flag = False
    parts: Annotated[tuple[DiagramPart, ...], Field(min_length=1, max_length=8)]
    connections: Annotated[tuple[Connection, ...], Field(max_length=8)] = ()
    callouts: Annotated[tuple[Callout, ...], Field(max_length=6)] = ()


class FlowStage(VisualModel):
    stage_id: Identifier
    label: StageLabel


class FlowDiagramProps(VisualModel):
    type: Literal["flow_diagram"]
    stages: Annotated[tuple[FlowStage, ...], Field(min_length=2, max_length=6)]
    direction: Literal["vertical", "horizontal"] = "vertical"


class CodeToken(VisualModel):
    text: CodeTokenText
    tone: Literal["keyword", "field", "plain"] = "plain"
    key: TargetKey | None = None


CodeLine = Annotated[tuple[CodeToken, ...], Field(min_length=1, max_length=8)]


class CodeSnippetProps(VisualModel):
    type: Literal["code_snippet"]
    lines: Annotated[tuple[CodeLine, ...], Field(min_length=1, max_length=6)] = Field(
        description="Display-only tokens; never executed or evaluated.")
    font_px: _int(44, 68) = 68
    caption: LabelText | None = None
    highlight_color_role: StrokeRole = "accent"


class GraphSlope(VisualModel):
    slope_id: Identifier
    t0: Unit
    t1: Unit
    label: LabelText | None = None


class ValueMarker(VisualModel):
    t: Unit
    label: LabelText | None = None


class MotionGraphProps(VisualModel):
    type: Literal["motion_graph"]
    x_label: LabelText
    y_label: LabelText
    samples: Annotated[tuple[Unit, ...], Field(min_length=2, max_length=64)] = Field(
        description="Curve values (0..1) at evenly spaced normalized times, joined linearly.")
    color_role: StrokeRole = "primary"
    value_marker: ValueMarker | None = None
    slopes: Annotated[tuple[GraphSlope, ...], Field(max_length=3)] = ()
    trace_from: Unit = Field(0.0, description="Normalized time where move_along_path starts its point.")


class MechanicalLabel(VisualModel):
    text: LabelText
    at: UnitPoint
    to: UnitPoint | None = None


class MechanicalIllustrationProps(VisualModel):
    type: Literal["labeled_mechanical_illustration"]
    outline: Annotated[tuple[Polyline, ...], Field(min_length=1, max_length=12)] = Field(
        description="Generic structure line art in unit space; asserts no specific product.")
    path: Polyline
    path_color_role: StrokeRole = "primary"
    labels: Annotated[tuple[MechanicalLabel, ...], Field(max_length=6)] = ()


ComponentProps = Annotated[
    Union[AnimatedTextProps, CoordinateGridProps, MovingObjectProps, PathTracingProps, LayerStackProps,
          TechnicalDiagramProps, FlowDiagramProps, CodeSnippetProps, MotionGraphProps,
          MechanicalIllustrationProps],
    Field(discriminator="type"),
]

PROPS_MODELS: dict[str, type[VisualModel]] = {
    model.model_fields["type"].annotation.__args__[0]: model  # type: ignore[union-attr]
    for model in ComponentProps.__origin__.__args__  # type: ignore[attr-defined]
}


# ------------------------------------------------------- elements and scenes

class AnimationStep(VisualModel):
    """One operation over a window of a storyboard beat, as fractions of that beat."""

    operation: AnimationOperation
    beat_id: BeatId
    start: Unit = 0.0
    end: Unit = 1.0
    easing: Easing = "in_out_cubic"
    target: TargetKey | None = Field(None, description="For highlight: the stage, part, token key, layer or slope.")


class VisualElement(VisualModel):
    element_id: Identifier
    layer: _int(0, 63) = Field(description="Paint order within the scene; higher is in front; unique per scene.")
    box: Box
    component: ComponentProps
    animations: Annotated[tuple[AnimationStep, ...], Field(min_length=1, max_length=8)]
    claim_ids: Annotated[tuple[UUID, ...], Field(max_length=8)] = ()
    illustrative_label: LabelText | None = Field(
        None, description="Shown on the element when it depicts an illustrative example, not a sourced fact.")


class SceneComposition(VisualModel):
    scene_id: SceneId
    elements: Annotated[tuple[VisualElement, ...], Field(min_length=1, max_length=12)]


class CompositionIdentity(VisualModel):
    storyboard_id: UUID
    script_id: UUID
    script_sha256: Sha256
    narration_fingerprint: Fingerprint
    narration_sha256: Sha256


class VisualComposition(VisualModel):
    composition_schema: Literal["studioflow.visual-composition.v1"]
    catalog_version: Literal["1.0"]
    composition_id: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{2,63}$")]
    title: TitleText
    identity: CompositionIdentity
    is_synthetic_test_data: Flag
    notice: NoticeText | None = None
    scenes: Annotated[tuple[SceneComposition, ...], Field(min_length=1, max_length=12)]


# ------------------------------------------- storyboard outline (validation input)

class OutlineBeat(VisualModel):
    beat_id: BeatId
    component: ComponentType
    is_illustrative_example: Flag
    claim_ids: tuple[UUID, ...] = ()
    duration_frames: Annotated[int, Field(ge=1, le=100000, strict=True)]


class OutlineScene(VisualModel):
    scene_id: SceneId
    claim_ids: tuple[UUID, ...] = ()
    beats: Annotated[tuple[OutlineBeat, ...], Field(min_length=1, max_length=12)]


class StoryboardOutline(VisualModel):
    """The timing-free facts a composition is checked against (from a saved Storyboard)."""

    identity: CompositionIdentity
    scenes: Annotated[tuple[OutlineScene, ...], Field(min_length=1, max_length=12)]
