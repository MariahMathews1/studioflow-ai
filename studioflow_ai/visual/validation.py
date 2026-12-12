"""Deterministic validation of visual compositions, with fixed rule codes.

parse -> structural schema (Pydantic, JSON semantics) -> rules. The renderer implements
the same rules and codes in renderer/src/composition/validate.ts; shared fixtures in
contracts/visual/fixtures/ fail the tests on either side if the two ever disagree.

All geometry is in canvas pixels, computed with the same float expressions on both
sides. Text fit uses the catalog's character-width ESTIMATES.
"""

from dataclasses import dataclass
import json
import math
import re
from typing import Any

from pydantic import ValidationError

from studioflow_ai.storyboard.contracts import Storyboard
from studioflow_ai.visual.catalog import CANVAS, COMPONENTS, TEXT_METRICS, TEXT_STYLES
from studioflow_ai.visual.contracts import (
    PROPS_MODELS, CompositionIdentity, StoryboardOutline, VisualComposition, VisualElement,
)


RULE_CODES = (
    "schema", "unknown_component", "unsafe_text", "synthetic_notice_missing", "duplicate_id", "duplicate_layer",
    "outside_frame", "caption_safe_area_violation", "outside_content_safe_area", "box_too_small",
    "invalid_geometry", "degenerate_path", "text_does_not_fit", "unknown_reference", "unsupported_animation",
    "missing_entrance", "invalid_animation", "animation_order", "unknown_beat", "identity_mismatch",
    "scene_coverage", "beat_component_missing", "unknown_claim", "illustrative_label_missing",
    "animation_too_short",
)
UNSAFE_TEXT = re.compile(r"(://|\bwww\.|javascript:|vbscript:|data:[a-z]+/)", re.IGNORECASE)
SYNTHETIC_MARKER = "SYNTHETIC TEST DATA"
M = TEXT_METRICS


@dataclass(frozen=True)
class Issue:
    code: str
    path: str
    message: str


@dataclass(frozen=True)
class ValidationReport:
    composition: VisualComposition | None
    issues: tuple[Issue, ...]

    @property
    def ok(self) -> bool:
        return not self.issues

    @property
    def codes(self) -> list[str]:
        return sorted({issue.code for issue in self.issues})


# ------------------------------------------------------------------- parsing

def parse_composition(data: Any) -> tuple[VisualComposition | None, list[Issue]]:
    """Structural parse with JSON semantics (the same input a renderer or model sees)."""
    try:
        text = data if isinstance(data, str) else json.dumps(data, allow_nan=False)
        raw = json.loads(text, parse_constant=_reject_constant)
    except ValueError:
        return None, [Issue("schema", "composition", "Input must be finite JSON.")]
    unknown = [
        Issue("unknown_component", f"scenes.{si}.elements.{ei}.component.type",
              f"Unknown component type {element['component'].get('type')!r}.")
        for si, scene in enumerate(_list(raw, "scenes"))
        for ei, element in enumerate(_list(scene, "elements"))
        if isinstance(element, dict) and isinstance(element.get("component"), dict)
        and not (isinstance(element["component"].get("type"), str) and element["component"]["type"] in PROPS_MODELS)
    ]
    if unknown:
        return None, unknown
    try:
        return VisualComposition.model_validate_json(text), []
    except ValidationError as error:
        return None, [Issue("schema", ".".join(map(str, e["loc"])) or "composition", e["msg"])
                      for e in error.errors()]


def _reject_constant(name: str) -> None:
    raise ValueError(f"non-finite number {name}")


def _list(value: Any, key: str) -> list[Any]:
    found = value.get(key) if isinstance(value, dict) else None
    return found if isinstance(found, list) else []


def outline_from_storyboard(storyboard: Storyboard) -> StoryboardOutline:
    return StoryboardOutline(
        identity=CompositionIdentity(
            storyboard_id=storyboard.id, script_id=storyboard.script_id, script_sha256=storyboard.script_sha256,
            narration_fingerprint=storyboard.narration_fingerprint, narration_sha256=storyboard.narration_sha256),
        scenes=tuple({
            "scene_id": scene.scene_id, "claim_ids": scene.claim_ids,
            "beats": tuple({"beat_id": b.beat_id, "component": b.component,
                            "is_illustrative_example": b.is_illustrative_example, "claim_ids": b.claim_ids,
                            "duration_frames": b.end_frame - b.start_frame} for b in scene.beats),
        } for scene in storyboard.scenes),
    )


# -------------------------------------------------------------- measurement

def text_width(text: str, font_px: float, em: float = M["average_char_em"]) -> float:
    return len(text) * font_px * em


def headline_lines(text: str, font_px: float, width: float) -> int | None:
    """Greedy word-wrap line count, or None when a single word is wider than the box."""
    gap = font_px * M["headline_word_gap_em"]
    lines, line = 1, 0.0
    for word in text.split(" "):
        w = text_width(word, font_px)
        if w > width:
            return None
        if line == 0:
            line = w
        elif line + gap + w <= width:
            line = line + gap + w
        else:
            lines, line = lines + 1, w
    return lines


def polyline_length(points: list[tuple[float, float]], closed: bool) -> float:
    vertices = points + [points[0]] if closed and len(points) > 1 else points
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(vertices, vertices[1:]))


Rect = tuple[float, float, float, float]  # x, y, width, height


def _to_px(box: Any, point: Any) -> tuple[float, float]:
    return box.x + point.x * box.width, box.y + point.y * box.height


def _label_rect(center: tuple[float, float], text: str) -> Rect:
    width = text_width(text, M["label_font_px"]) + M["label_padding_px"]
    return center[0] - width / 2, center[1] - M["label_height_px"] / 2, width, M["label_height_px"]


def _beat_number(beat_id: str) -> int:
    return int(beat_id[-2:])


# -------------------------------------------------------------------- rules

class _Collector:
    def __init__(self) -> None:
        self.issues: list[Issue] = []

    def add(self, code: str, path: str, message: str) -> None:
        self.issues.append(Issue(code, path, message))

    def place(self, path: str, rect: Rect) -> None:
        x, y, w, h = rect
        content, captions = CANVAS["content_safe_area"], CANVAS["caption_reserved_area"]
        if x < 0 or y < 0 or x + w > CANVAS["width"] or y + h > CANVAS["height"]:
            self.add("outside_frame", path, "Geometry extends beyond the 1080 x 1920 frame.")
        elif (x < captions["x"] + captions["width"] and captions["x"] < x + w
              and y < captions["y"] + captions["height"] and captions["y"] < y + h):
            self.add("caption_safe_area_violation", path, "Geometry overlaps the caption reserved area.")
        elif (x < content["x"] or y < content["y"] or x + w > content["x"] + content["width"]
              or y + h > content["y"] + content["height"]):
            self.add("outside_content_safe_area", path, "Geometry leaves the content safe area.")

    def label(self, path: str, center: tuple[float, float], text: str) -> None:
        rect = _label_rect(center, text)
        if rect[2] > M["label_max_width_px"]:
            self.add("text_does_not_fit", path, "Label is wider than the maximum label width.")
        self.place(path, rect)

    def path(self, path: str, box: Any, points: tuple[Any, ...], closed: bool) -> None:
        if closed and len(points) < 3:
            self.add("degenerate_path", path, "A closed path needs at least three points.")
        elif polyline_length([_to_px(box, p) for p in points], closed) < 1:
            self.add("degenerate_path", path, "Path has no visible length.")

    def unique(self, path: str, ids: list[str]) -> None:
        if len(ids) != len(set(ids)):
            self.add("duplicate_id", path, "Identifiers must be unique.")


def _component(c: _Collector, path: str, element: VisualElement) -> set[str] | None:
    """Component-specific geometry and text checks; returns valid highlight targets."""
    box, comp = element.box, element.component
    kind = comp.type
    if kind == "animated_text":
        px = TEXT_STYLES[comp.text_style]
        lines = headline_lines(comp.text, px, box.width)
        if lines is None or lines > M["headline_max_lines"] or (
                lines * px * M["headline_line_height"] + (lines - 1) * px * M["headline_row_gap_em"] > box.height):
            c.add("text_does_not_fit", f"{path}.text", "Headline does not fit its box in three lines.")
        if comp.emphasis_word is not None and comp.emphasis_word >= len(comp.text.split(" ")):
            c.add("unknown_reference", f"{path}.emphasis_word", "Emphasis word index is beyond the text.")
        return None
    if kind == "coordinate_grid":
        if box.width % comp.cell_px or box.height % comp.cell_px:
            c.add("invalid_geometry", f"{path}.cell_px", "Cell size must divide the box width and height.")
        if comp.axes is not None:
            for axis, x, y in (("x", box.x + box.width - 12, box.y + box.height + 14), ("y", box.x - 54, box.y - 26)):
                text = getattr(comp.axes, axis)
                c.place(f"{path}.axes.{axis}", (x, y, text_width(text, M["axis_label_font_px"]), 52))
        c.unique(f"{path}.points", [p.point_id for p in comp.points])
        for i, point in enumerate(comp.points):
            if point.label is not None:
                x, y = _to_px(box, point.at)
                c.label(f"{path}.points.{i}.label", (x, y - 60), point.label)
        return None
    if kind == "moving_object":
        if len(comp.path) > 1:
            c.path(f"{path}.path", box, comp.path, comp.closed)
        return None
    if kind == "path_tracing":
        c.path(f"{path}.points", box, comp.points, comp.closed)
        return None
    if kind == "layer_stack":
        rim = max(comp.profile) * box.width / 2 * M["iso_tilt"]
        if (box.height - 2 * rim - (comp.layer_count - 1) * comp.gap_px) / comp.layer_count < M["min_layer_height_px"]:
            c.add("box_too_small", f"{path}.layer_count", "Box is too short for these layers and gap.")
        return {str(i) for i in range(comp.layer_count)}
    if kind == "technical_diagram":
        ids = [p.part_id for p in comp.parts]
        c.unique(f"{path}.parts", ids)
        for i, part in enumerate(comp.parts):
            r = part.rect
            if r.x + r.width > 1 or r.y + r.height > 1:
                c.add("invalid_geometry", f"{path}.parts.{i}.rect", "Part rect leaves the unit box.")
            if part.label is not None and (
                    text_width(part.label, M["label_font_px"]) + M["stage_label_padding_px"] > r.width * box.width):
                c.add("text_does_not_fit", f"{path}.parts.{i}.label", "Part label is wider than the part.")
        for i, link in enumerate(comp.connections):
            if link.from_id not in ids or link.to_id not in ids or link.from_id == link.to_id:
                c.add("unknown_reference", f"{path}.connections.{i}", "Connection must join two different parts.")
        for i, callout in enumerate(comp.callouts):
            c.label(f"{path}.callouts.{i}", _to_px(box, callout.at), callout.text)
        return set(ids)
    if kind == "flow_diagram":
        ids = [s.stage_id for s in comp.stages]
        c.unique(f"{path}.stages", ids)
        n, gap = len(comp.stages), M["flow_gap_px"]
        if comp.direction == "vertical":
            node_w, node_h = float(box.width), (box.height - (n - 1) * gap) / n
        else:
            node_w, node_h = (box.width - (n - 1) * gap) / n, float(box.height)
        if node_w < M["flow_min_node_px"]["width"] or node_h < M["flow_min_node_px"]["height"]:
            c.add("box_too_small", f"{path}.stages", "Box is too small for this many stages.")
        for i, stage in enumerate(comp.stages):
            if text_width(stage.label, M["stage_label_font_px"]) + M["stage_label_padding_px"] > node_w:
                c.add("text_does_not_fit", f"{path}.stages.{i}.label", "Stage label is wider than its block.")
        return set(ids)
    if kind == "code_snippet":
        font = comp.font_px
        widest = max(sum(text_width(t.text, font, M["monospace_char_em"]) + M["code_token_padding_px"] for t in line)
                     + (len(line) - 1) * font * M["code_token_gap_em"] for line in comp.lines)
        height = (M["code_padding_px"]["vertical"] + (M["code_caption_px"] if comp.caption is not None else 0)
                  + len(comp.lines) * font * M["code_line_height"])
        if widest + M["code_padding_px"]["horizontal"] > box.width or height > box.height:
            c.add("text_does_not_fit", f"{path}.lines", "Code does not fit its panel without wrapping.")
        return {t.key for line in comp.lines for t in line if t.key is not None}
    if kind == "motion_graph":
        c.unique(f"{path}.slopes", [s.slope_id for s in comp.slopes])
        for i, slope in enumerate(comp.slopes):
            if slope.t0 >= slope.t1:
                c.add("invalid_geometry", f"{path}.slopes.{i}", "Slope must have t0 < t1.")
        if comp.trace_from >= 1:
            c.add("invalid_geometry", f"{path}.trace_from", "trace_from must be below 1.")
        targets = {s.slope_id for s in comp.slopes}
        return targets | {"value"} if comp.value_marker is not None else targets
    # labeled_mechanical_illustration
    for i, line in enumerate(comp.outline):
        c.path(f"{path}.outline.{i}", box, line, False)
    c.path(f"{path}.path", box, comp.path, False)
    for i, label in enumerate(comp.labels):
        x, y = _to_px(box, label.at)
        width = text_width(label.text, M["mechanical_label_font_px"])
        c.place(f"{path}.labels.{i}", (x - width / 2, y - 40, width, 52))
    return None


def _requirement_missing(element: VisualElement, operation: str) -> bool:
    comp = element.component
    if operation == "emphasize" and comp.type == "animated_text":
        return comp.emphasis_word is None
    if operation == "explode":
        return comp.gap_px == 0
    if operation == "move_along_path" and comp.type == "moving_object":
        return len(comp.path) < 2
    if operation == "connect" and comp.type == "technical_diagram":
        return not comp.connections
    if operation == "reveal_labels":
        return not {"coordinate_grid": lambda: comp.points, "technical_diagram": lambda: comp.callouts,
                    "labeled_mechanical_illustration": lambda: comp.labels}[comp.type]()
    return False


def _animations(c: _Collector, path: str, scene_id: str, element: VisualElement, targets: set[str] | None) -> None:
    entry = COMPONENTS[element.component.type]
    steps = element.animations
    for k, step in enumerate(steps):
        p = f"{path}.animations.{k}"
        if step.operation not in entry.operations:
            c.add("unsupported_animation", p, f"{element.component.type} does not support {step.operation}.")
            continue
        if not step.beat_id.startswith(f"{scene_id}-"):
            c.add("unknown_beat", p, "Animation references a beat outside its scene.")
        if step.start >= step.end:
            c.add("invalid_animation", p, "Animation start must be before its end.")
        if step.operation == "highlight":
            if step.target is None or (targets is not None and step.target not in targets):
                c.add("invalid_animation", p, "Highlight needs a target that exists in the component.")
        elif step.target is not None:
            c.add("invalid_animation", p, "Only highlight takes a target.")
        if _requirement_missing(element, step.operation):
            c.add("invalid_animation", p, f"{step.operation} needs configuration the component lacks.")
    if steps[0].operation not in entry.entrance:
        c.add("missing_entrance", f"{path}.animations.0", "The first step must be an entrance operation.")
    keys = [(_beat_number(s.beat_id), s.start) for s in steps]
    exits = [k for k, s in enumerate(steps) if s.operation == "exit"]
    if any(b < a for a, b in zip(keys, keys[1:])) or len(exits) > 1 or (exits and exits[0] != len(steps) - 1):
        c.add("animation_order", f"{path}.animations", "Steps must be chronological with exit last.")


def _visible_in(element: VisualElement, beat_number: int) -> bool:
    first = _beat_number(element.animations[0].beat_id)
    exits = [s for s in element.animations if s.operation == "exit"]
    last = _beat_number(exits[-1].beat_id) if exits else math.inf
    return first <= beat_number <= last


def _outline(c: _Collector, composition: VisualComposition, outline: StoryboardOutline) -> None:
    if composition.identity != outline.identity:
        c.add("identity_mismatch", "identity", "Composition does not match the storyboard's script and narration.")
    expected = [s.scene_id for s in outline.scenes]
    if [s.scene_id for s in composition.scenes] != expected:
        c.add("scene_coverage", "scenes", f"Scenes must be exactly {expected} in order.")
    by_id = {s.scene_id: s for s in outline.scenes}
    for si, scene in enumerate(composition.scenes):
        board = by_id.get(scene.scene_id)
        if board is None:
            continue
        beats = {b.beat_id: b for b in board.beats}
        claims = set(board.claim_ids) | {cid for b in board.beats for cid in b.claim_ids}
        for ei, element in enumerate(scene.elements):
            path = f"scenes.{si}.elements.{ei}"
            if set(element.claim_ids) - claims:
                c.add("unknown_claim", f"{path}.claim_ids", "Claim IDs must belong to this storyboard scene.")
            for k, step in enumerate(element.animations):
                beat = beats.get(step.beat_id)
                if beat is None:
                    c.add("unknown_beat", f"{path}.animations.{k}", "Beat is not in this storyboard scene.")
                elif beat.duration_frames * (step.end - step.start) < 1:
                    c.add("animation_too_short", f"{path}.animations.{k}", "Step window is shorter than a frame.")
        for beat in board.beats:
            if not any(e.component.type == beat.component and any(s.beat_id == beat.beat_id for s in e.animations)
                       for e in scene.elements):
                c.add("beat_component_missing", f"scenes.{si}",
                      f"{beat.beat_id} needs a {beat.component} element animated in it.")
            if beat.is_illustrative_example and not any(
                    e.illustrative_label is not None and _visible_in(e, _beat_number(beat.beat_id))
                    for e in scene.elements):
                c.add("illustrative_label_missing", f"scenes.{si}",
                      f"{beat.beat_id} is an illustrative example and needs a visible illustrative label.")


def _strings(value: Any, path: str = "") -> list[tuple[str, str]]:
    if isinstance(value, str):
        return [(path, value)]
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in _strings(v, f"{path}.{k}" if path else k)]
    if isinstance(value, list):
        return [s for i, v in enumerate(value) for s in _strings(v, f"{path}.{i}")]
    return []


def check_rules(composition: VisualComposition, outline: StoryboardOutline | None = None) -> list[Issue]:
    c = _Collector()
    for path, text in _strings(composition.model_dump(mode="json")):
        if UNSAFE_TEXT.search(text):
            c.add("unsafe_text", path, "Text must not contain URLs or script schemes.")
    if composition.is_synthetic_test_data and (composition.notice is None or SYNTHETIC_MARKER not in composition.notice):
        c.add("synthetic_notice_missing", "notice", f"Synthetic compositions must say {SYNTHETIC_MARKER}.")
    c.unique("scenes", [s.scene_id for s in composition.scenes])
    c.unique("scenes.elements", [e.element_id for s in composition.scenes for e in s.elements])
    for si, scene in enumerate(composition.scenes):
        layers: set[int] = set()
        for ei, element in enumerate(scene.elements):
            path = f"scenes.{si}.elements.{ei}"
            if element.layer in layers:
                c.add("duplicate_layer", f"{path}.layer", "Layers must be unique within a scene.")
            layers.add(element.layer)
            box = element.box
            c.place(f"{path}.box", (box.x, box.y, box.width, box.height))
            min_w, min_h = COMPONENTS[element.component.type].min_size
            if box.width < min_w or box.height < min_h:
                c.add("box_too_small", f"{path}.box", f"Box is below {min_w} x {min_h} px.")
            targets = _component(c, f"{path}.component", element)
            if element.illustrative_label is not None and (
                    text_width(element.illustrative_label, M["label_font_px"]) + M["label_padding_px"] > box.width):
                c.add("text_does_not_fit", f"{path}.illustrative_label", "Illustrative label is wider than the box.")
            _animations(c, path, scene.scene_id, element, targets)
    if outline is not None:
        _outline(c, composition, outline)
    return c.issues


def validate_composition(data: Any, outline: StoryboardOutline | dict[str, Any] | None = None) -> ValidationReport:
    """Parse and check a composition; with an outline, also check storyboard coverage and identity."""
    if isinstance(outline, dict):
        outline = StoryboardOutline.model_validate_json(json.dumps(outline))
    composition, issues = parse_composition(data)
    if composition is None:
        return ValidationReport(None, tuple(issues))
    return ValidationReport(composition, tuple(check_rules(composition, outline)))
