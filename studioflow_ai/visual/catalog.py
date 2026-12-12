"""Versioned component catalog: what each storyboard component can be configured to do.

The catalog describes ONLY what the existing renderer primitives (renderer/src/graphics)
can draw. "primitives_implemented" means configurable React primitives exist and every
listed property maps onto their props. Since Phase 5.2, "generic_rendering":
"implemented" means renderer/src/composition renders a validated composition of the
type through an adapter. The pilot keeps its hand-built scenes.

catalog_document() and composition_json_schema() are the exported, committed artifacts
(contracts/visual/). The renderer and the future Visual Composition Agent read those.
"""

from dataclasses import dataclass
from typing import Any

from studioflow_ai.storyboard.contracts import ChannelStyle
from studioflow_ai.visual.contracts import (
    CATALOG_VERSION, COMPOSITION_SCHEMA, PROPS_MODELS, StoryboardOutline, VisualComposition, VisualElement,
)


CATALOG_SCHEMA = "studioflow.component-catalog.v1"

_STYLE = ChannelStyle()
CANVAS: dict[str, Any] = {
    "width": _STYLE.width,
    "height": _STYLE.height,
    "fps": _STYLE.fps,
    "content_safe_area": _STYLE.content_safe_area.model_dump(exclude={"schema_version"}),
    "caption_reserved_area": _STYLE.caption_reserved_area.model_dump(exclude={"schema_version"}),
    "platform_ui_reserved_bottom_px": _STYLE.platform_ui_reserved_bottom_px,
}
COLOR_ROLES = {"primary": _STYLE.primary, "secondary": _STYLE.secondary, "accent": _STYLE.accent,
               "text": _STYLE.text, "muted": _STYLE.muted}
# Font sizes the renderer's design tokens use (renderer/src/design/tokens.ts typography).
TEXT_STYLES = {"display": 104, "heading": _STYLE.heading_font_px, "body": _STYLE.body_font_px}

# Deterministic text-size ESTIMATES (no font shaping): average glyph width as a
# fraction of font size. Used to reject text that clearly cannot fit; not exact layout.
TEXT_METRICS = {
    "average_char_em": 0.56,
    "monospace_char_em": 0.6,
    "headline_line_height": 1.05,
    "headline_row_gap_em": 0.12,
    "headline_word_gap_em": 0.25,
    "headline_max_lines": _STYLE.max_text_lines_per_beat,
    "label_font_px": 44,
    "label_padding_px": 54,
    "label_height_px": 77,
    "label_max_width_px": 600,
    "mechanical_label_font_px": 40,
    "stage_label_font_px": 52,
    "stage_label_padding_px": 48,
    "flow_gap_px": 64,
    "flow_min_node_px": {"width": 160, "height": 96},
    "code_padding_px": {"horizontal": 80, "vertical": 68},
    "code_token_padding_px": 20,
    "code_token_gap_em": 0.28,
    "code_line_height": 1.3,
    "code_caption_px": 46,
    "graph_inset_px": {"left": 70, "right": 60, "top": 80, "bottom": 90},
    "axis_label_font_px": 40,
    "iso_tilt": 0.4,
    "min_layer_height_px": 4,
}

EASINGS = ("linear", "in_out_cubic", "out_cubic", "in_cubic", "out_quad", "in_out_sine", "out_back")

OPERATIONS = {
    "enter": "The component's entrance (fade, draw-on or word reveal; see each component).",
    "exit": "Fade the element out; it stays hidden afterwards. Must be the last step.",
    "trace": "Draw a path or curve progressively by length or time.",
    "move_along_path": "Move a marker along the configured path or curve.",
    "highlight": "Emphasize one named sub-part given by target.",
    "connect": "Draw the arrows between stages or parts.",
    "reveal_labels": "Reveal the labels, callouts or points.",
    "type": "Type the code tokens character by character.",
    "build": "Stack the layers upward one by one.",
    "explode": "Separate the stacked layers to gap_px.",
    "emphasize": "Component-specific emphasis (underline, glow or arrival burst).",
}

TIMING_RULES = (
    "A composition contains no frame numbers or seconds. Each animation step names a storyboard beat and a "
    "start/end fraction (0..1) of that beat; the renderer derives frames from the approved storyboard.",
    "Steps of an element are chronological (beat order, then start). The first step must be one of the "
    "component's entrance operations; exit, if present, is last. An element is visible from its first step "
    "until its exit (or the end of its scene).",
    "Every storyboard scene appears once, in order. Every storyboard beat has a step in an element of the "
    "beat's component type. Each step window lasts at least one frame.",
    "Several steps of one operation split it into consecutive parts: its progress is the mean of the steps' "
    "eased progress, so motion continues across beats without resetting.",
    "highlight is per target: a new highlight rises while earlier targets fade by the same amount, and the "
    "latest one holds. emphasize holds once complete, except moving_object's burst, which plays once.",
    "Without a type step, code is shown in full; without an enter step, a moving_object appears at full size.",
    "An illustrative_label is drawn inside the element box's top-right corner; keep that corner clear.",
)
SAFETY_RULES = (
    "Closed objects: unknown fields are rejected, so timing, styles or code cannot be smuggled in.",
    "Text is plain display text: no markup, template, escape or control characters, and no URL-like or "
    "script-scheme content. Code snippet tokens are displayed, never executed.",
    "Colors are channel roles and typography is a channel text style; no raw CSS, colors or fonts.",
    "No external assets: every visual is drawn by an existing renderer primitive.",
)

_COMMON_LIMITATION = "Geometry and text fit are deterministic estimates, not measured browser layout."


@dataclass(frozen=True)
class ComponentEntry:
    description: str
    primitives: tuple[str, ...]
    operations: dict[str, str]
    entrance: tuple[str, ...]
    highlight_target: str | None
    min_size: tuple[int, int]
    coordinate_space: str
    example: dict[str, Any]
    limitations: tuple[str, ...]


def _step(operation: str, beat: str = "scene-01-beat-01", start: float = 0.0, end: float = 1.0,
          **extra: Any) -> dict[str, Any]:
    return {"operation": operation, "beat_id": beat, "start": start, "end": end, **extra}


COMPONENTS: dict[str, ComponentEntry] = {
    "animated_text": ComponentEntry(
        description="Short headline revealed word by word, with an optional cyan emphasis word and amber underline.",
        primitives=("AnimatedText",),
        operations={"enter": "Words rise in, staggered evenly across the window.",
                    "emphasize": "Amber underline grows under the emphasis word.", "exit": "Fade out."},
        entrance=("enter",), highlight_target=None, min_size=(200, 60),
        coordinate_space="Text is laid out inside the box; the box height reserves its lines.",
        example={"element_id": "headline", "layer": 10, "box": {"x": 72, "y": 600, "width": 936, "height": 240},
                 "component": {"type": "animated_text", "text": "From file to motion", "emphasis_word": 3},
                 "animations": [_step("enter", end=0.4), _step("emphasize", start=0.4, end=0.6)]},
        limitations=("One emphasis word; colors fixed to the channel treatment.",
                     "Each word's spring settles about 20 frames after it starts.", _COMMON_LIMITATION),
    ),
    "coordinate_grid": ComponentEntry(
        description="Square-cell grid with optional axes and labeled points for positions.",
        primitives=("CoordinateGrid", "Axes", "MovingMarker", "TechLabel"),
        operations={"enter": "Grid lines (and axes) grow in with a diagonal stagger.",
                    "reveal_labels": "Points and their labels appear.", "exit": "Fade out."},
        entrance=("enter",), highlight_target=None, min_size=(160, 160),
        coordinate_space="Points are unit coordinates of the box; (0, 1) is the bottom-left grid corner.",
        example={"element_id": "grid", "layer": 1, "box": {"x": 140, "y": 400, "width": 800, "height": 800},
                 "component": {"type": "coordinate_grid", "cell_px": 80, "major_every": 5,
                               "axes": {"x": "X", "y": "Y"},
                               "points": [{"point_id": "target", "at": {"x": 0.6, "y": 0.4}, "label": "Target"}]},
                 "animations": [_step("enter", end=0.5), _step("reveal_labels", start=0.5, end=0.8)]},
        limitations=("Two-dimensional only; no numbered ticks.", "Grid lines use the fixed line color.",
                     _COMMON_LIMITATION),
    ),
    "moving_object": ComponentEntry(
        description="Glowing marker that moves along a route (e.g. an active tool position).",
        primitives=("MovingMarker",),
        operations={"enter": "Marker scales in at the first point.",
                    "move_along_path": "Marker moves along the route by length.",
                    "emphasize": "One-shot ring burst at the current position.", "exit": "Fade out."},
        entrance=("enter", "move_along_path"), highlight_target=None, min_size=(40, 40),
        coordinate_space="Route points are unit coordinates of the box.",
        example={"element_id": "marker", "layer": 5, "box": {"x": 140, "y": 400, "width": 800, "height": 800},
                 "component": {"type": "moving_object", "closed": True,
                               "path": [{"x": 0.2, "y": 0.8}, {"x": 0.8, "y": 0.8}, {"x": 0.8, "y": 0.2},
                                        {"x": 0.2, "y": 0.2}]},
                 "animations": [_step("enter", end=0.1), _step("move_along_path", start=0.1, end=0.95)]},
        limitations=("A marker, not an arbitrary object drawing.", "Constant speed along the route length.",
                     _COMMON_LIMITATION),
    ),
    "path_tracing": ComponentEntry(
        description="Polyline drawn progressively by length, with a soft glow.",
        primitives=("TracedPath",),
        operations={"trace": "Path draws from its first point.", "emphasize": "Glow swells (e.g. on completion).",
                    "exit": "Fade out."},
        entrance=("trace",), highlight_target=None, min_size=(40, 40),
        coordinate_space="Points are unit coordinates of the box.",
        example={"element_id": "route", "layer": 4, "box": {"x": 140, "y": 400, "width": 800, "height": 800},
                 "component": {"type": "path_tracing", "closed": True, "ghost_opacity": 0.3,
                               "points": [{"x": 0.2, "y": 0.8}, {"x": 0.8, "y": 0.8}, {"x": 0.8, "y": 0.2},
                                          {"x": 0.2, "y": 0.2}]},
                 "animations": [_step("trace", start=0.1, end=0.95)]},
        limitations=("Straight segments only (no curves).", _COMMON_LIMITATION),
    ),
    "layer_stack": ComponentEntry(
        description="Isometric stack of slabs built upward from a radius profile, optionally exploded.",
        primitives=("LayerStack",),
        operations={"build": "Layers drop into place bottom to top.",
                    "highlight": "One layer turns amber (target: layer index, 0 = bottom).",
                    "explode": "Layers separate to gap_px.", "exit": "Fade out."},
        entrance=("build",), highlight_target="layer index", min_size=(240, 240),
        coordinate_space="The stack is centered in the box; radii are fractions of half the box width.",
        example={"element_id": "stack", "layer": 3, "box": {"x": 240, "y": 500, "width": 600, "height": 600},
                 "component": {"type": "layer_stack", "profile": [0.9, 0.8, 0.6, 0.35], "layer_count": 8,
                               "gap_px": 18},
                 "animations": [_step("build", end=0.6), _step("highlight", start=0.6, end=0.8, target="3")]},
        limitations=("Round (lathe-like) slabs only.", "One highlighted layer at a time.", _COMMON_LIMITATION),
    ),
    "technical_diagram": ComponentEntry(
        description="Panel with generic parts (blocks, a motor icon, timing ticks), arrows and callouts.",
        primitives=("IllustrationPanel", "DiagramNode", "Motor", "TimingTicks", "Arrow", "TechLabel"),
        operations={"enter": "Panel and parts appear.", "connect": "Arrows draw between parts.",
                    "highlight": "One part glows (target: part_id).", "reveal_labels": "Callouts appear.",
                    "exit": "Fade out."},
        entrance=("enter",), highlight_target="part_id", min_size=(320, 240),
        coordinate_space="Part rects and callout points are unit coordinates of the box.",
        example={"element_id": "diagram", "layer": 2, "box": {"x": 96, "y": 420, "width": 888, "height": 700},
                 "component": {"type": "technical_diagram", "title": "CONTROLLER",
                               "parts": [{"part_id": "board", "kind": "node", "label": "Board",
                                          "rect": {"x": 0.08, "y": 0.2, "width": 0.4, "height": 0.25}},
                                         {"part_id": "motor", "kind": "motor", "label": "Motor",
                                          "rect": {"x": 0.6, "y": 0.15, "width": 0.3, "height": 0.35}}],
                               "connections": [{"from_id": "board", "to_id": "motor"}]},
                 "animations": [_step("enter", end=0.3), _step("connect", start=0.3, end=0.6),
                                _step("highlight", start=0.6, end=0.9, target="motor")]},
        limitations=("Part kinds limited to node, motor and timing_ticks.",
                     "The pilot's printer drawing (FilamentPrinter) is pilot-specific and not in the catalog.",
                     "Arrows join part centers.", _COMMON_LIMITATION),
    ),
    "flow_diagram": ComponentEntry(
        description="Two to six ordered stages connected by arrows, laid out evenly in the box.",
        primitives=("DiagramNode", "Arrow"),
        operations={"enter": "Stages appear one after another across the window.",
                    "connect": "Arrows draw between consecutive stages.",
                    "highlight": "One stage glows (target: stage_id).", "exit": "Fade out."},
        entrance=("enter",), highlight_target="stage_id", min_size=(320, 240),
        coordinate_space="Stages are spaced evenly along the direction with a fixed gap for arrows.",
        example={"element_id": "chain", "layer": 2, "box": {"x": 150, "y": 255, "width": 780, "height": 830},
                 "component": {"type": "flow_diagram", "stages": [
                     {"stage_id": "model", "label": "3D model"}, {"stage_id": "slicer", "label": "Slicer"},
                     {"stage_id": "gcode", "label": "G-code"}, {"stage_id": "firmware", "label": "Firmware"}]},
                 "animations": [_step("enter", end=0.5), _step("connect", start=0.3, end=0.7),
                                _step("highlight", start=0.7, end=1.0, target="firmware")]},
        limitations=("Linear chains only (no branches).", "Plain blocks with a single label.",
                     _COMMON_LIMITATION),
    ),
    "code_snippet": ComponentEntry(
        description="A few monospaced display lines typed in, with key-based token highlights.",
        primitives=("CodeSnippet",),
        operations={"enter": "Panel fades up.", "type": "Characters type in with a caret.",
                    "highlight": "Tokens with the target key glow.", "exit": "Fade out."},
        entrance=("enter", "type"), highlight_target="token key", min_size=(400, 160),
        coordinate_space="Panel width is the box width; lines must fit without wrapping.",
        example={"element_id": "code", "layer": 4, "box": {"x": 120, "y": 480, "width": 840, "height": 300},
                 "component": {"type": "code_snippet", "caption": "ILLUSTRATIVE INSTRUCTION", "lines": [[
                     {"text": "G1", "tone": "keyword"}, {"text": "[X]", "tone": "field", "key": "X"},
                     {"text": "[Y]", "tone": "field", "key": "Y"}]]},
                 "animations": [_step("enter", end=0.1), _step("type", start=0.1, end=0.5),
                                _step("highlight", start=0.5, end=0.8, target="X")]},
        limitations=("At most 6 lines of 8 tokens; no braces, backslashes or backticks.",
                     "Display only: never executed.", _COMMON_LIMITATION),
    ),
    "motion_graph": ComponentEntry(
        description="Simple plot such as speed over time: word-labeled axes, a sampled curve and overlays.",
        primitives=("MotionGraph",),
        operations={"enter": "Axes draw on.", "trace": "Curve draws left to right.",
                    "move_along_path": "A point traces the curve from trace_from.",
                    "highlight": "Show the value bar (target: value) or a slope triangle (target: slope_id).",
                    "exit": "Fade out."},
        entrance=("enter",), highlight_target="value or slope_id", min_size=(400, 360),
        coordinate_space="The plot area is the box inset for axis labels; samples are 0..1 values.",
        example={"element_id": "graph", "layer": 2, "box": {"x": 110, "y": 420, "width": 860, "height": 640},
                 "component": {"type": "motion_graph", "x_label": "Time", "y_label": "Speed",
                               "samples": [0.0, 0.45, 0.8, 0.8, 0.8, 0.45, 0.0],
                               "slopes": [{"slope_id": "accel", "t0": 0.0, "t1": 0.3, "label": "Speeding up"}]},
                 "animations": [_step("enter", end=0.2), _step("trace", start=0.2, end=0.7),
                                _step("highlight", start=0.7, end=1.0, target="accel")]},
        limitations=("Word labels only: no numeric ticks or units.", "Curve is piecewise linear between samples.",
                     _COMMON_LIMITATION),
    ),
    "labeled_mechanical_illustration": ComponentEntry(
        description="Generic line-art structure with a moving part tracing a path and labels with leaders.",
        primitives=("MechanicalIllustration",),
        operations={"enter": "Outline draws on.", "move_along_path": "Moving part traces the path.",
                    "reveal_labels": "Labels (and leaders) appear.", "exit": "Fade out."},
        entrance=("enter",), highlight_target=None, min_size=(240, 240),
        coordinate_space="Outline, path and labels are unit coordinates of the box.",
        example={"element_id": "machine", "layer": 2, "box": {"x": 96, "y": 470, "width": 420, "height": 560},
                 "component": {"type": "labeled_mechanical_illustration",
                               "outline": [[{"x": 0.06, "y": 0.96}, {"x": 0.94, "y": 0.96}],
                                           [{"x": 0.1, "y": 0.96}, {"x": 0.1, "y": 0.06}, {"x": 0.9, "y": 0.06},
                                            {"x": 0.9, "y": 0.96}]],
                               "path": [{"x": 0.22, "y": 0.5}, {"x": 0.78, "y": 0.5}, {"x": 0.78, "y": 0.7},
                                        {"x": 0.22, "y": 0.7}],
                               "labels": [{"text": "Frame", "at": {"x": 0.5, "y": 0.2}}]},
                 "animations": [_step("enter", end=0.4), _step("move_along_path", start=0.4, end=1.0)]},
        limitations=("Generic outlines only; must not depict a specific product.", "One moving part.",
                     _COMMON_LIMITATION),
    ),
}


# ------------------------------------------------------------------ export

def _resolve(schema: dict[str, Any], defs: dict[str, Any]) -> dict[str, Any]:
    while "$ref" in schema:
        schema = {**defs[schema["$ref"].rsplit("/", 1)[1]], **{k: v for k, v in schema.items() if k != "$ref"}}
    return schema


_KEEP = ("const", "enum", "minimum", "maximum", "exclusiveMinimum", "minLength", "maxLength", "pattern", "format",
         "minItems", "maxItems", "default", "description")


def _describe(schema: dict[str, Any], defs: dict[str, Any]) -> dict[str, Any]:
    """Compact, prompt-friendly description of one JSON Schema node."""
    schema = _resolve(schema, defs)
    variants = schema.get("anyOf")
    if variants and any(v.get("type") == "null" for v in variants):
        inner = next(v for v in variants if v.get("type") != "null")
        out = {**_describe(inner, defs), "nullable": True}
        out.update({k: schema[k] for k in ("default", "description") if k in schema})
        return out
    out: dict[str, Any] = {"type": schema.get("type", "string")}
    out.update({k: schema[k] for k in _KEEP if k in schema})
    if out["type"] == "array":
        out["items"] = _describe(schema["items"], defs)
    elif out["type"] == "object":
        required = set(schema.get("required", ()))
        out["properties"] = {name: {**_describe(sub, defs), "required": name in required}
                             for name, sub in schema["properties"].items()}
    return out


def properties_table(component: str) -> dict[str, Any]:
    schema = PROPS_MODELS[component].model_json_schema()
    described = _describe(schema, schema.get("$defs", {}))
    return {name: spec for name, spec in described["properties"].items() if name != "type"}


def composition_json_schema() -> dict[str, Any]:
    schema = VisualComposition.model_json_schema()
    schema["$id"] = f"{COMPOSITION_SCHEMA}.schema.json"
    return schema


def outline_json_schema() -> dict[str, Any]:
    return StoryboardOutline.model_json_schema()


def catalog_document() -> dict[str, Any]:
    return {
        "catalog": CATALOG_SCHEMA,
        "catalog_version": CATALOG_VERSION,
        "composition_schema": COMPOSITION_SCHEMA,
        "generated_from": "studioflow_ai/visual (Pydantic). Regenerate: python -m scripts.export_visual_contracts",
        "canvas": CANVAS,
        "color_roles": COLOR_ROLES,
        "text_styles": TEXT_STYLES,
        "text_metrics": TEXT_METRICS,
        "text_fitting": {
            "rules": [
                "Character limits and component minimum boxes do NOT guarantee fit. All dimensions are pixels except part rects (unit fractions).",
                "animated_text defaults to display 104px; heading is 84px, body is 56px. Never invent a font/style. Max 42 characters and 3 natural word-wrapped lines; no forced newlines or splitting words.",
                "Estimated glyph width = characters * font_px * 0.56; word gap = font_px * 0.25. Height = lines * font_px * 1.05 + (lines - 1) * font_px * 0.12. Reserve extra vertical room.",
                "technical_diagram part labels are single-line 44px. Required part width = chars * 44 * 0.56 + 48. Actual width = part.rect.width * element.box.width. Prefer 6-12 character labels; allocate at least 200px for Sensor, 280px for Detector.",
                "flow_diagram stage labels are single-line 52px: chars * 52 * 0.56 + 48. Horizontal stage width = (box.width - (stage_count-1)*64)/stage_count. Prefer vertical flows for several long labels; vertical node height must be >=96px.",
                "Callout/grid labels use 44px plus 54px padding and a 600px cap: at most 22 characters can pass that cap, despite schema allowing 32. Illustrative labels also need this width inside their element box.",
                "code_snippet font range is 44-68px (default 68); tokens never wrap. Allow 80px horizontal padding, 20px per token and .28em token gaps; height adds 68px padding, 46px when captioned, and 1.3*font_px per line.",
                "Content boxes and labels must remain in x72-1008, y220-1280. Caption area y1320-1580 is reserved. Shorten wording only during generation; software never edits your text to repair layout.",
            ],
            "validated_examples": [
                {"type": "animated_text", "text": "Round-trip travel time", "text_style": "body",
                 "box": {"x": 72, "y": 240, "width": 936, "height": 180}},
                {"type": "technical_diagram", "label": "Sensor", "panel_width": 888,
                 "part_rect": {"x": 0.1, "y": 0.25, "width": 0.25, "height": 0.25}},
                {"type": "flow_diagram", "direction": "vertical", "labels": ["Emit", "Reflect", "Detect"],
                 "box": {"x": 200, "y": 400, "width": 680, "height": 600}},
            ],
        },
        "easings": list(EASINGS),
        "operations": OPERATIONS,
        "timing_rules": list(TIMING_RULES),
        "safety_rules": list(SAFETY_RULES),
        "element_properties": {name: spec for name, spec in _describe(
            VisualElement.model_json_schema(), VisualElement.model_json_schema()["$defs"])["properties"].items()
            if name != "component"},
        "components": {
            name: {
                "description": entry.description,
                "renderer_status": "primitives_implemented",
                "generic_rendering": "implemented",
                "renderer_primitives": list(entry.primitives),
                "properties": properties_table(name),
                "operations": entry.operations,
                "entrance_operations": list(entry.entrance),
                "highlight_target": entry.highlight_target,
                "layout": {"min_width_px": entry.min_size[0], "min_height_px": entry.min_size[1],
                           "coordinate_space": entry.coordinate_space,
                           "must_fit": "content safe area; never the caption reserved area"},
                "example": entry.example,
                "limitations": list(entry.limitations),
            }
            for name, entry in COMPONENTS.items()
        },
    }
