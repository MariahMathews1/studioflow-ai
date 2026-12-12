"""Safe text-fit diagnostics and a finite, wording-preserving layout pass.

The existing validator remains authoritative. No strings, timing, references,
scientific geometry or renderer code are generated/rewritten here.
"""

from math import ceil
import re
from types import SimpleNamespace
from typing import Literal

from pydantic import Field

from studioflow_ai.storyboard.contracts import ComponentType
from .catalog import CANVAS, TEXT_METRICS as M, TEXT_STYLES
from .contracts import Box, Identifier, SceneId, VisualModel
from .validation import headline_lines, text_width, validate_composition
from studioflow_ai.providers import InvalidResponseError, ValidationIssue


class TextFitDiagnostic(VisualModel):
    rule_code: Literal["text_does_not_fit"] = "text_does_not_fit"
    scene_id: SceneId
    element_id: Identifier
    element_index: int = Field(ge=0)
    component_type: ComponentType
    property: str = Field(pattern=r"^(component\.)?(text|parts\.\d+\.label|stages\.\d+\.label|points\.\d+\.label|callouts\.\d+|lines|illustrative_label)$")
    text_length: int = Field(ge=0)
    box: Box
    available_width: float
    available_height: float
    font_px: float
    font_style: Literal["display", "heading", "body", "fixed_label", "monospace"]
    required_width: float | None = None
    required_height: float | None = None


class LayoutAdjustment(VisualModel):
    scene_id: SceneId
    element_id: Identifier
    property: Literal["box", "component.text_style", "component.font_px", "component.parts", "component.direction"]
    before: dict
    after: dict
    reason: Literal["text_does_not_fit"] = "text_does_not_fit"


def validation_error(report, adjustments=()):
    error = InvalidResponseError(issues=tuple(ValidationIssue(("composition",), code) for code in report.codes))
    error.text_fit_diagnostics = text_diagnostics(report)
    error.layout_adjustments = tuple(adjustments)
    return error


def text_diagnostics(report) -> tuple[TextFitDiagnostic, ...]:
    if report.composition is None:
        return ()
    diagnostics = []
    for issue in report.issues:
        match = re.fullmatch(r"scenes\.(\d+)\.elements\.(\d+)\.(.+)", issue.path)
        if issue.code != "text_does_not_fit" or not match:
            continue
        si, ei, prop = int(match[1]), int(match[2]), match[3]
        scene = report.composition.scenes[si]
        element = scene.elements[ei]
        comp, box = element.component, element.box
        width, height, font, style = float(box.width), float(box.height), 44.0, "fixed_label"
        required_width, required_height = None, None
        if prop == "component.text":
            text, font, style = comp.text, float(TEXT_STYLES[comp.text_style]), comp.text_style
            lines = headline_lines(text, font, box.width)
            required_width = max(text_width(word, font) for word in text.split(" "))
            required_height = None if lines is None else lines * font * M["headline_line_height"] + (lines - 1) * font * M["headline_row_gap_em"]
        elif prop.startswith("component.parts."):
            part = comp.parts[int(prop.split(".")[2])]
            text = part.label
            width, height = part.rect.width * box.width, part.rect.height * box.height
            required_width = text_width(text, font) + M["stage_label_padding_px"]
        elif prop.startswith("component.stages."):
            text, font = comp.stages[int(prop.split(".")[2])].label, float(M["stage_label_font_px"])
            if comp.direction == "horizontal":
                width = (box.width - (len(comp.stages) - 1) * M["flow_gap_px"]) / len(comp.stages)
            else:
                height = (box.height - (len(comp.stages) - 1) * M["flow_gap_px"]) / len(comp.stages)
            required_width = text_width(text, font) + M["stage_label_padding_px"]
        elif prop == "component.lines":
            text = "".join(t.text for line in comp.lines for t in line)
            font, style = float(comp.font_px), "monospace"
            required_width = max(sum(text_width(t.text, font, M["monospace_char_em"]) + M["code_token_padding_px"] for t in line)
                                 + (len(line) - 1) * font * M["code_token_gap_em"] for line in comp.lines) + M["code_padding_px"]["horizontal"]
            required_height = M["code_padding_px"]["vertical"] + (M["code_caption_px"] if comp.caption is not None else 0) + len(comp.lines) * font * M["code_line_height"]
        else:
            if prop == "illustrative_label":
                text = element.illustrative_label
            elif prop.startswith("component.points."):
                text = comp.points[int(prop.split(".")[2])].label
                width = float(M["label_max_width_px"])
            elif prop.startswith("component.callouts."):
                text = comp.callouts[int(prop.split(".")[2])].text
                width = float(M["label_max_width_px"])
            else:
                continue
            required_width = text_width(text, font) + M["label_padding_px"]
        diagnostics.append(TextFitDiagnostic(scene_id=scene.scene_id, element_id=element.element_id,
                          element_index=ei, component_type=comp.type, property=prop, text_length=len(text), box=box,
                          available_width=width, available_height=height, font_px=font, font_style=style,
                          required_width=required_width, required_height=required_height))
    return tuple(diagnostics)


def _area(a, b):
    return max(0, min(a.x + a.width, b.x + b.width) - max(a.x, b.x)) * max(0, min(a.y + a.height, b.y + b.height) - max(a.y, b.y))


def _visible_together(a, b):
    def interval(e):
        first = e.animations[0]
        exits = [s for s in e.animations if s.operation == "exit"]
        return (int(first.beat_id[-2:]) + first.start,
                int(exits[-1].beat_id[-2:]) + exits[-1].end if exits else float("inf"))
    a0, a1 = interval(a)
    b0, b1 = interval(b)
    return max(a0, b0) < min(a1, b1)


def _occupied(element):
    """Conservative footprint including labels allowed outside a component box."""
    box, comp = element.box, element.component
    rects = [(box.x, box.y, box.width, box.height)]
    def label(point, text, font=44, pad=54, dy=0, height=77):
        width = text_width(text, font) + pad
        rects.append((box.x + point.x * box.width - width / 2,
                      box.y + point.y * box.height + dy - height / 2, width, height))
    if comp.type == "coordinate_grid":
        if comp.axes:
            rects += [(box.x - 54, box.y - 26, 52, 52),
                      (box.x + box.width - 12, box.y + box.height + 14, 52, 52)]
        for point in comp.points:
            if point.label:
                label(point.at, point.label, dy=-60)
    elif comp.type == "technical_diagram":
        for callout in comp.callouts:
            label(callout.at, callout.text)
    elif comp.type == "labeled_mechanical_illustration":
        for item in comp.labels:
            label(item.at, item.text, font=40, pad=0, dy=-14, height=52)
    if element.illustrative_label:
        rects.append((box.x, box.y + 7, box.width, 77))
    left, top = min(r[0] for r in rects) - 12, min(r[1] for r in rects) - 12
    right, bottom = max(r[0] + r[2] for r in rects) + 12, max(r[1] + r[3] for r in rects) + 12
    return SimpleNamespace(x=left, y=top, width=right-left, height=bottom-top)


def _clear(box, old_box, element, others):
    safe = CANVAS["content_safe_area"]
    if (box.x < safe["x"] or box.y < safe["y"] or box.x + box.width > safe["x"] + safe["width"]
            or box.y + box.height > safe["y"] + safe["height"]):
        return False
    # Shrinking typography inside its unchanged box does not enlarge its footprint.
    # Any expansion/move needs clear space, even if an overlay might be intentional.
    return box == old_box or all(not _visible_together(element, other) or _area(box, _occupied(other)) == 0 for other in others)


def _variants(element, scene, coregistered=False):
    """Wording-preserving candidates. ``coregistered`` (offline repair only) lets a
    centred node widening ignore overlays drawn in the same box: unit-space
    geometry such as a beam through part centres stays aligned when the centre is
    unchanged. Every result is still fully validated by the caller."""
    comp, box = element.component, element.box
    others = [e for e in scene.elements if e.element_id != element.element_id]
    if comp.type == "animated_text":
        styles = [s for s, px in TEXT_STYLES.items() if 56 <= px <= TEXT_STYLES[comp.text_style]]
        for style in styles:
            if style != comp.text_style:
                lines = headline_lines(comp.text, TEXT_STYLES[style], box.width)
                if lines is not None and lines <= M["headline_max_lines"] and box.height >= ceil(lines * TEXT_STYLES[style] * M["headline_line_height"] + (lines - 1) * TEXT_STYLES[style] * M["headline_row_gap_em"]) + 24:
                    yield element.model_copy(update={"component": comp.model_copy(update={"text_style": style})})
        safe = CANVAS["content_safe_area"]
        # At most 3 styles x 3 widths x 3 locations; natural word wrap is already
        # implemented by the renderer. Never insert line breaks or split words.
        for style in styles:
            px = TEXT_STYLES[style]
            for width in dict.fromkeys((box.width, min(safe["width"], ceil(box.width * 1.25)), safe["width"])):
                lines = headline_lines(comp.text, px, width)
                if lines is None or lines > M["headline_max_lines"]:
                    continue
                height = max(box.height, ceil(lines * px * M["headline_line_height"] + (lines - 1) * px * M["headline_row_gap_em"]) + 24)
                if height > safe["height"]:
                    continue
                x = min(max(box.x - (width - box.width) // 2, safe["x"]), safe["x"] + safe["width"] - width)
                y = min(box.y, safe["y"] + safe["height"] - height)
                for top in dict.fromkeys((y, safe["y"], safe["y"] + safe["height"] - height)):
                    new = Box(x=x, y=top, width=width, height=height)
                    if _clear(new, box, element, others):
                        yield element.model_copy(update={"box": new, "component": comp.model_copy(update={"text_style": style})})
    elif comp.type == "code_snippet":
        for px in (56, 44):
            if px < comp.font_px:
                yield element.model_copy(update={"component": comp.model_copy(update={"font_px": px})})
    elif comp.type == "flow_diagram" and comp.direction == "horizontal":
        if all(not _visible_together(element, other) or _area(box, _occupied(other)) == 0 for other in others):
            yield element.model_copy(update={"component": comp.model_copy(update={"direction": "vertical"})})
    elif comp.type == "technical_diagram":
        parts = list(comp.parts)
        for index, part in enumerate(parts):
            if part.kind != "node" or part.label is None:
                continue
            required = ceil(text_width(part.label, M["label_font_px"]) + M["stage_label_padding_px"]) + 8
            if required <= part.rect.width * box.width or required > box.width:
                continue
            r = part.rect
            width = required / box.width
            height = max(r.height, M["label_height_px"] / box.height)
            if height > 1:
                continue
            rect = r.model_copy(update={"x": max(0.0, min(r.x + (r.width - width) / 2, 1 - width)),
                                        "width": width, "height": height})
            def pixels(value):
                return SimpleNamespace(x=box.x + value.x * box.width, y=box.y + value.y * box.height,
                                       width=value.width * box.width, height=value.height * box.height)
            new, old = pixels(rect), pixels(r)
            centred = abs((rect.x + rect.width / 2) - (r.x + r.width / 2)) < 1e-9
            if (rect.y + rect.height > 1 or comp.title is not None and rect.y * box.height < 80
                    or any(_area(new, pixels(other.rect)) for k, other in enumerate(parts) if k != index)
                    or any(_visible_together(element, other) and _area(new, _occupied(other)) > _area(old, _occupied(other))
                           and not (coregistered and centred and other.box == box) for other in others)):
                continue
            # Callouts can occupy space independently of parts: leave such panels
            # to the model/human rather than guess their intended relationship.
            if comp.callouts:
                continue
            parts[index] = part.model_copy(update={"rect": rect})
        if tuple(parts) != comp.parts:
            yield element.model_copy(update={"component": comp.model_copy(update={"parts": tuple(parts)})})


FIT_POLICIES = ("text-fit-v1", "offline-repair-v1")


def _text_issues(report):
    return [i for i in report.issues if i.code == "text_does_not_fit"]


def _other_issues(report):
    return {(i.code, i.path) for i in report.issues if i.code != "text_does_not_fit"}


def fit_composition(data, outline, *, policy="text-fit-v1"):
    """One finite pass (<= 30 variants per element), full validation each time.

    text-fit-v1 (generation path): only a strict reduction in text failures is
    accepted and any other violation blocks adjustment entirely.
    offline-repair-v1 (explicit offline repair only): text failures may be reduced
    alongside other violations, which are never repaired, hidden or allowed to
    grow: every accepted variant leaves the non-text issues a subset of before.
    Repeated calls on a successful configuration do nothing.
    """
    if policy not in FIT_POLICIES:
        raise ValueError("unknown text-fit policy")
    repair = policy == "offline-repair-v1"
    report = validate_composition(data, outline)
    changes = []
    if (report.codes != ["text_does_not_fit"] if not repair
            else report.composition is None or "text_does_not_fit" not in report.codes):
        return report, tuple(changes)
    current = report.composition
    for si, scene in enumerate(current.scenes):
        for ei, element in enumerate(scene.elements):
            prefix = f"scenes.{si}.elements.{ei}."
            if not any(issue.path.startswith(prefix) for issue in report.issues):
                continue
            for candidate in _variants(element, current.scenes[si], coregistered=repair):
                elements = list(current.scenes[si].elements)
                elements[ei] = candidate
                scenes = list(current.scenes)
                scenes[si] = scenes[si].model_copy(update={"elements": tuple(elements)})
                updated = current.model_copy(update={"scenes": tuple(scenes)})
                checked = validate_composition(updated.model_dump(mode="json"), outline)
                if repair:
                    if (checked.composition is None or not _other_issues(checked) <= _other_issues(report)
                            or len(_text_issues(checked)) >= len(_text_issues(report))):
                        continue
                elif set(checked.codes) - {"text_does_not_fit"} or len(checked.issues) >= len(report.issues):
                    continue
                for prop in ("box", "component.text_style", "component.font_px", "component.parts", "component.direction"):
                    def value(e):
                        obj = e.model_dump(mode="json")
                        for key in prop.split("."):
                            obj = obj.get(key) if isinstance(obj, dict) else None
                        return obj
                    before, after = value(element), value(candidate)
                    if before != after:
                        # Part records omit wording: only geometry changes are allowed.
                        if prop == "component.parts":
                            before = [p["rect"] for p in before]
                            after = [p["rect"] for p in after]
                        changes.append(LayoutAdjustment(scene_id=scene.scene_id, element_id=element.element_id,
                                                        property=prop, before={"value": before}, after={"value": after}))
                current, report = checked.composition, checked
                break
    return report, tuple(changes)
