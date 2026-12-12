"""Storyboard contracts: channel style, component vocabulary, model draft, timed storyboard.

The language model returns a StoryboardDraft without any times. Deterministic code
(timing.py) maps it onto measured narration and produces the frame-exact Storyboard.
"""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from studioflow_ai.models import ContractModel, NonEmptyText, PositiveInteger
from studioflow_ai.providers import TokenUsage


HexColor = Annotated[str, Field(pattern=r"^#[0-9A-F]{6}$")]
Frame = Annotated[int, Field(ge=0, strict=True)]
Seconds = Annotated[float, Field(ge=0, strict=True)]
ScreenText = Annotated[str, Field(min_length=1, max_length=42)]
ShortText = Annotated[str, Field(min_length=1, max_length=240)]
Label = Annotated[str, Field(min_length=1, max_length=32)]


# ---------------------------------------------------------------- channel style

class Rect(ContractModel):
    x: Frame
    y: Frame
    width: PositiveInteger
    height: PositiveInteger


class ChannelStyle(ContractModel):
    """Default visual identity; every value is planned design, not a rendered result."""

    width: Literal[1080] = 1080
    height: Literal[1920] = 1920
    fps: Literal[30] = 30
    background: HexColor = "#0B1220"
    primary: HexColor = "#22D3EE"
    secondary: HexColor = "#A78BFA"
    accent: HexColor = "#F59E0B"
    text: HexColor = "#F8FAFC"
    muted: HexColor = "#64748B"
    font_family: NonEmptyText = "Inter (planned; SIL Open Font License)"
    heading_font_px: PositiveInteger = 84
    body_font_px: PositiveInteger = 56
    minimum_font_px: PositiveInteger = 44
    max_text_lines_per_beat: PositiveInteger = 3
    content_safe_area: Rect = Rect(x=72, y=220, width=936, height=1060)
    caption_reserved_area: Rect = Rect(x=72, y=1320, width=936, height=260)
    platform_ui_reserved_bottom_px: PositiveInteger = 340
    aesthetic: tuple[NonEmptyText, ...] = (
        "clean technical diagrams with thin cyan strokes on deep navy",
        "modern educational motion graphics that demonstrate the narrated mechanism",
        "mobile-readable typography with short labels, never paragraphs",
        "purple for secondary structures, amber only to highlight the key change",
        "lower area kept clear for future captions and platform interface",
    )

    @model_validator(mode="after")
    def validate_layout(self) -> Self:
        for area in (self.content_safe_area, self.caption_reserved_area):
            if area.x + area.width > self.width or area.y + area.height > self.height:
                raise ValueError("style areas must fit inside the frame")
        if self.content_safe_area.y + self.content_safe_area.height > self.caption_reserved_area.y:
            raise ValueError("content must not overlap the caption reservation")
        if self.caption_reserved_area.y + self.caption_reserved_area.height > (
                self.height - self.platform_ui_reserved_bottom_px):
            raise ValueError("captions must stay above the platform interface")
        if self.minimum_font_px > min(self.body_font_px, self.heading_font_px):
            raise ValueError("minimum font size exceeds configured text sizes")
        return self


# --------------------------------------------------------- component vocabulary

ComponentType = Literal[
    "animated_text", "coordinate_grid", "moving_object", "path_tracing", "layer_stack",
    "technical_diagram", "flow_diagram", "code_snippet", "motion_graph",
    "labeled_mechanical_illustration",
]


class ComponentSpec(ContractModel):
    name: ComponentType
    purpose: NonEmptyText
    expected_props: tuple[NonEmptyText, ...]
    renderer_status: Literal["planned", "implemented"] = "planned"


COMPONENTS: dict[str, ComponentSpec] = {spec.name: spec for spec in (
    ComponentSpec(name="animated_text", purpose="Short headline or keyword reveal",
                  expected_props=("text", "emphasis_word", "color_role")),
    ComponentSpec(name="coordinate_grid", purpose="X/Y(/Z) axes and grid for positions",
                  expected_props=("axes", "range", "highlighted_points")),
    ComponentSpec(name="moving_object", purpose="An object (e.g. nozzle) moving between points",
                  expected_props=("object", "from", "to", "easing")),
    ComponentSpec(name="path_tracing", purpose="A line drawn progressively along a path",
                  expected_props=("points", "stroke_color_role", "draw_speed")),
    ComponentSpec(name="layer_stack", purpose="Model sliced into stacked layers",
                  expected_props=("layer_count", "highlighted_layer")),
    ComponentSpec(name="technical_diagram", purpose="Labeled schematic of parts and relations",
                  expected_props=("parts", "connections", "labels")),
    ComponentSpec(name="flow_diagram", purpose="Ordered stages connected by arrows",
                  expected_props=("stages", "active_stage")),
    ComponentSpec(name="code_snippet", purpose="A few monospaced command lines with highlights",
                  expected_props=("lines", "highlight_tokens")),
    ComponentSpec(name="motion_graph", purpose="Simple plot such as speed over time",
                  expected_props=("x_label", "y_label", "curve_shape")),
    ComponentSpec(name="labeled_mechanical_illustration",
                  purpose="Simplified original drawing of a mechanism with labels",
                  expected_props=("mechanism", "labels", "moving_parts")),
)}
IMPLEMENTED_COMPONENTS: frozenset[str] = frozenset(
    name for name, spec in COMPONENTS.items() if spec.renderer_status == "implemented")

AnimationType = Literal[
    "fade_in", "slide_in", "scale_in", "draw_on", "trace_path", "move_along_path",
    "stack_build", "highlight", "typewriter", "morph", "camera_pan", "camera_zoom",
]
Layout = Literal["centered", "full_frame_diagram", "visual_top_text_bottom", "split_vertical",
                 "grid_focus"]
Transition = Literal["none", "cut", "crossfade", "slide_up", "slide_left", "zoom_through", "morph"]
GraphicKind = Literal["axis", "grid", "point", "arrow", "path", "label", "layer", "nozzle",
                      "print_bed", "motor", "belt", "box", "curve", "code_line", "icon"]
ColorRole = Literal["primary", "secondary", "accent", "text", "muted"]


# ------------------------------------------------------- model draft (no times)

class DraftModel(BaseModel):
    """Nested model output: immutable, closed, no per-object schema_version noise."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True,
                              allow_inf_nan=False, hide_input_in_errors=True)


class GraphicElement(DraftModel):
    kind: GraphicKind
    label: Label | None
    color_role: ColorRole


class AssetRequirement(DraftModel):
    description: ShortText
    kind: Literal["original_vector", "original_diagram", "icon", "font"]
    origin: Literal["create_original"]


class BeatDraft(DraftModel):
    narration_cue: ShortText
    component: ComponentType
    animation: AnimationType
    visual_description: ShortText
    on_screen_text: tuple[ScreenText, ...] = Field(max_length=3)
    graphic_elements: tuple[GraphicElement, ...] = Field(max_length=8)
    motion: ShortText
    is_illustrative_example: bool
    claim_ids: tuple[UUID, ...]
    asset_requirements: tuple[AssetRequirement, ...] = Field(max_length=3)


class SceneDraft(DraftModel):
    segment_id: UUID
    visual_description: ShortText
    layout: Layout
    transition_in: Transition
    claim_ids: tuple[UUID, ...]
    beats: tuple[BeatDraft, ...] = Field(min_length=1, max_length=6)


class StoryboardDraft(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    title: Annotated[str, Field(min_length=1, max_length=120)]
    visual_summary: Annotated[str, Field(min_length=1, max_length=600)]
    scenes: tuple[SceneDraft, ...] = Field(min_length=1, max_length=12)


# ------------------------------------------------ timed storyboard (deterministic)

class Beat(BeatDraft):
    beat_id: Annotated[str, Field(pattern=r"^scene-\d{2}-beat-\d{2}$")]
    sequence_order: PositiveInteger
    start_frame: Frame
    end_frame: Frame
    start_seconds: Seconds
    end_seconds: Seconds


class Scene(DraftModel):
    scene_id: Annotated[str, Field(pattern=r"^scene-\d{2}$")]
    sequence_order: PositiveInteger
    segment_id: UUID
    narration_start_seconds: Seconds
    narration_end_seconds: Seconds
    start_frame: Frame
    end_frame: Frame
    start_seconds: Seconds
    end_seconds: Seconds
    visual_description: ShortText
    layout: Layout
    transition_in: Transition
    claim_ids: tuple[UUID, ...]
    beats: tuple[Beat, ...] = Field(min_length=1)


TIMING_BASIS = (
    "Scene windows come from FFprobe-measured narration segments; each scene keeps the "
    "pause that follows its segment, so scenes tile the whole audio with no gaps. Beat "
    "starts inside a segment are word-proportional estimates from the beat's narration "
    "cue, snapped to frames. They are not forced-alignment timestamps."
)


class Storyboard(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    id: UUID
    project_id: UUID
    workflow_id: UUID
    script_id: UUID
    script_revision: PositiveInteger
    script_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    narration_fingerprint: Annotated[str, Field(pattern=r"^[0-9a-f]{16}$")]
    narration_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    narration_duration_seconds: Seconds
    fps: Literal[30] = 30
    total_frames: PositiveInteger
    title: NonEmptyText
    visual_summary: NonEmptyText
    style: ChannelStyle
    scenes: tuple[Scene, ...] = Field(min_length=1)
    timing_basis: Literal[TIMING_BASIS] = TIMING_BASIS

    @model_validator(mode="after")
    def validate_timeline(self) -> Self:
        if self.total_frames < self.narration_duration_seconds * self.fps - 1e-6:
            raise ValueError("storyboard must cover the complete narration audio")
        cursor = 0
        for index, scene in enumerate(self.scenes, start=1):
            if scene.sequence_order != index or scene.scene_id != f"scene-{index:02d}":
                raise ValueError("scenes must be identified and ordered consecutively")
            if scene.start_frame != cursor or scene.end_frame <= scene.start_frame:
                raise ValueError("scenes must be contiguous with no gaps or overlaps")
            beat_cursor = scene.start_frame
            for number, beat in enumerate(scene.beats, start=1):
                if (beat.sequence_order != number
                        or beat.beat_id != f"{scene.scene_id}-beat-{number:02d}"):
                    raise ValueError("beats must be identified and ordered consecutively")
                if beat.start_frame != beat_cursor or beat.end_frame <= beat.start_frame:
                    raise ValueError("beats must tile their scene with no gaps or overlaps")
                beat_cursor = beat.end_frame
            if beat_cursor != scene.end_frame:
                raise ValueError("beats must end with their scene")
            cursor = scene.end_frame
        if cursor != self.total_frames:
            raise ValueError("scenes must end at the final frame")
        return self


ReviewFlagKind = Literal["text_not_in_narration_or_claims", "illustrative_example"]


class ReviewFlag(ContractModel):
    beat_id: NonEmptyText
    kind: ReviewFlagKind
    text: NonEmptyText | None = None
    unmatched_words: tuple[NonEmptyText, ...] = ()


class StoryboardResult(ContractModel):
    """The saved artifact: storyboard plus identity, provenance, usage, review state."""

    model_config = ConfigDict(hide_input_in_errors=True)

    storyboard: Storyboard
    execution_id: UUID
    generated_at: AwareDatetime
    provider: NonEmptyText
    model: NonEmptyText
    request_id: NonEmptyText | None
    usage: TokenUsage | None
    provider_is_simulated: Annotated[bool, Field(strict=True)]
    is_simulated: Annotated[bool, Field(strict=True)]
    input_is_synthetic: Annotated[bool, Field(strict=True)]
    spending_ledger_path: NonEmptyText | None = None
    review_flags: tuple[ReviewFlag, ...] = ()
    component_renderer_status: dict[ComponentType, Literal["planned", "implemented"]]
    review_status: Literal["unreviewed"] = "unreviewed"
    visual_fact_check_status: Literal["not_fact_checked"] = "not_fact_checked"
    publication_status: Literal["not_authorized"] = "not_authorized"
    notice: NonEmptyText

    @model_validator(mode="after")
    def validate_provenance(self) -> Self:
        if self.usage is not None and self.usage.is_simulated != self.provider_is_simulated:
            raise ValueError("usage origin must match the generating provider")
        if self.provider_is_simulated and not self.is_simulated:
            raise ValueError("a simulated provider makes the storyboard simulated")
        if (self.is_simulated or self.input_is_synthetic) and "UNSUITABLE FOR PUBLICATION" not in self.notice:
            raise ValueError("simulated/synthetic storyboards require a visible warning")
        used = {beat.component for scene in self.storyboard.scenes for beat in scene.beats}
        if set(self.component_renderer_status) != used:
            raise ValueError("component status must describe exactly the components used")
        return self
