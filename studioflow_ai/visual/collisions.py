"""Animation-aware collision diagnostics (Phase 5.6B.1). Advisory, never structural.

Presence follows the renderer exactly (`renderer/src/composition/timeline.ts`):
an element is drawn from the start of its first step until its exit ends (or the
scene ends). It is *settled* (fully opaque, fully entered) from the end of its
first step until its exit starts. Two elements can only collide while both are
present. If they overlap only while one fades out and the other fades in, that
is a handover (crossfade), not a collision.

Geometry mirrors the adapters. Precision is reported per region:

- ``estimated``: text measured with the catalog's deterministic text metrics
  (the same metrics the validators use);
- ``coarse``: a whole box stands in for text drawn somewhere inside it.

A finding is ``likely`` only when both regions are estimated or better and both
elements are settled at the same time. Everything else stays advisory.
Structural validation is unchanged.
"""

from dataclasses import dataclass
from typing import Literal

from .catalog import TEXT_METRICS as M, TEXT_STYLES
from .contracts import StoryboardOutline, VisualComposition, VisualElement
from .validation import headline_lines, text_width

Kind = Literal["text", "block", "mark"]
Precision = Literal["estimated", "coarse"]
Rect = tuple[float, float, float, float]

# Components whose box is an opaque or translucent panel/block when drawn.
PANELS = {"technical_diagram", "flow_diagram", "code_snippet", "layer_stack", "motion_graph"}
FADE_FRAMES = 1e-9


@dataclass(frozen=True)
class Region:
    kind: Kind
    precision: Precision
    rect: Rect | None = None                       # text and block regions
    points: tuple[tuple[float, float], ...] = ()   # mark polylines (canvas px)
    width: float = 0.0                             # mark stroke/marker width
    label: str = ""
    role: str = ""                                 # "panel" (whole box) or "tag" (illustrative label)


@dataclass(frozen=True)
class Presence:
    start: float          # first step start (scene-local frames)
    settled: float        # first step end
    leaving: float        # exit start (or scene end)
    end: float            # exit end (or scene end)


def beat_windows(outline: StoryboardOutline) -> dict[str, dict[str, tuple[int, int]]]:
    """Scene-local beat frame windows per scene, exactly as buildTimeline()."""
    out = {}
    for scene in outline.scenes:
        cursor, beats = 0, {}
        for beat in scene.beats:
            beats[beat.beat_id] = (cursor, cursor + beat.duration_frames)
            cursor += beat.duration_frames
        out[scene.scene_id] = beats
    return out


def scene_starts(outline: StoryboardOutline) -> dict[str, int]:
    cursor, starts = 0, {}
    for scene in outline.scenes:
        starts[scene.scene_id] = cursor
        cursor += sum(b.duration_frames for b in scene.beats)
    return starts


def step_window(step, beats: dict[str, tuple[int, int]]) -> tuple[float, float]:
    start, end = beats[step.beat_id]
    return start + (end - start) * step.start, start + (end - start) * step.end


def presence(element: VisualElement, beats: dict[str, tuple[int, int]]) -> Presence:
    scene_end = max(end for _, end in beats.values())
    first = step_window(element.animations[0], beats)
    exit_step = next((s for s in element.animations if s.operation == "exit"), None)
    leaving, end = step_window(exit_step, beats) if exit_step else (scene_end, scene_end)
    return Presence(first[0], min(first[1], leaving), leaving, end)


# ------------------------------------------------------------------ geometry

def _label_rect(cx: float, cy: float, text: str, font: float = M["label_font_px"], pad: float = M["label_padding_px"],
                height: float = M["label_height_px"]) -> Rect:
    width = text_width(text, font) + pad
    return cx - width / 2, cy - height / 2, width, height


def _px(box, point) -> tuple[float, float]:
    return box.x + point.x * box.width, box.y + point.y * box.height


def regions(element: VisualElement) -> list[Region]:
    box, c = element.box, element.component
    whole = (float(box.x), float(box.y), float(box.width), float(box.height))
    out: list[Region] = []
    if c.type == "animated_text":  # adapters.tsx animatedText: centred vertically, aligned per `align`
        size = TEXT_STYLES[c.text_style]
        lines = headline_lines(c.text, size, box.width) or 1
        height = lines * size * M["headline_line_height"] + (lines - 1) * size * M["headline_row_gap_em"]
        width = min(box.width, max(text_width(w, size) for w in c.text.split(" ")) if lines > 1
                    else text_width(c.text, size))
        x = box.x + (box.width - width) / 2 if c.align == "center" else box.x
        out.append(Region("text", "estimated", (x, box.y + (box.height - height) / 2, width, height), label=c.text))
    elif c.type == "coordinate_grid":
        out.append(Region("mark", "estimated", whole))  # thin grid lines: intentionally drawn under content
        for point in c.points:
            x, y = _px(box, point.at)
            if point.label:
                out.append(Region("text", "estimated", _label_rect(x, y - 60, point.label), label=point.label))
        if c.axes:
            out.append(Region("text", "estimated", (box.x + box.width - 12, box.y + box.height + 14,
                                                    text_width(c.axes.x, M["axis_label_font_px"]), 52), label=c.axes.x))
            out.append(Region("text", "estimated", (box.x - 54, box.y - 26, text_width(c.axes.y, M["axis_label_font_px"]), 52),
                              label=c.axes.y))
    elif c.type == "moving_object":
        out.append(Region("mark", "estimated", points=tuple(_px(box, p) for p in c.path), width=2 * c.radius_px))
    elif c.type == "path_tracing":
        pts = tuple(_px(box, p) for p in c.points)
        out.append(Region("mark", "estimated", points=pts + (pts[:1] if c.closed else ()), width=float(c.stroke_px)))
    elif c.type == "technical_diagram":  # IllustrationPanel + DiagramNode parts
        out.append(Region("block", "estimated", whole, role="panel"))
        if c.title:
            out.append(Region("text", "estimated", (box.x + 30, box.y + 26, text_width(c.title, 26), 32), label=c.title))
        for part in c.parts:
            r = (box.x + part.rect.x * box.width, box.y + part.rect.y * box.height,
                 part.rect.width * box.width, part.rect.height * box.height)
            out.append(Region("block", "estimated", r, label=part.part_id))
            if part.label:  # bare SVG text (no pill): glyph extent only
                font = M["label_font_px"] if part.kind == "node" else 40
                cy = r[1] + r[3] / 2 if part.kind == "node" else r[1] + r[3] - 26
                out.append(Region("text", "estimated", _label_rect(r[0] + r[2] / 2, cy, part.label, font, 0, font * 1.2),
                                  label=part.label))
        for callout in c.callouts:
            out.append(Region("text", "estimated", _label_rect(*_px(box, callout.at), callout.text), label=callout.text))
    elif c.type == "flow_diagram":
        n, gap = len(c.stages), M["flow_gap_px"]
        for i, stage in enumerate(c.stages):
            if c.direction == "vertical":
                h = (box.height - (n - 1) * gap) / n
                r = (box.x, box.y + i * (h + gap), box.width, h)
            else:
                w = (box.width - (n - 1) * gap) / n
                r = (box.x + i * (w + gap), box.y, w, box.height)
            out.append(Region("block", "estimated", r, label=stage.stage_id))
            font = M["stage_label_font_px"]  # DiagramNode bare text, centred
            out.append(Region("text", "estimated", _label_rect(r[0] + r[2] / 2, r[1] + r[3] / 2, stage.label, font, 0, font * 1.2),
                              label=stage.label))
    elif c.type == "labeled_mechanical_illustration":
        for line in (*c.outline, c.path):
            out.append(Region("mark", "estimated", points=tuple(_px(box, p) for p in line), width=6.0))
        for label in c.labels:
            x, y = _px(box, label.at)
            width = text_width(label.text, M["mechanical_label_font_px"])
            out.append(Region("text", "estimated", (x - width / 2, y - 40, width, 52), label=label.text))
    else:  # code_snippet, motion_graph, layer_stack: text somewhere inside a panel
        out.append(Region("block", "estimated", whole, role="panel"))
        if c.type in {"code_snippet", "motion_graph"}:
            out.append(Region("text", "coarse", whole, label=c.type))
    if element.illustrative_label is not None:  # VisualCompositionView TechLabel, right-anchored
        width = text_width(element.illustrative_label, 44) + M["label_padding_px"]
        out.append(Region("text", "estimated", (box.x + box.width - width, box.y + 46 - M["label_height_px"] / 2,
                                                 width, M["label_height_px"]), label=element.illustrative_label,
                          role="tag"))
    return out


def _intersection(a: Rect, b: Rect) -> float:
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def _contains(outer: Rect, inner: Rect) -> bool:
    return (outer[0] <= inner[0] and outer[1] <= inner[1] and inner[0] + inner[2] <= outer[0] + outer[2]
            and inner[1] + inner[3] <= outer[1] + outer[3])


def _mark_hits(mark: Region, rect: Rect) -> bool:
    """Does a stroked polyline enter the rectangle (sampled every 4 px)?"""
    pad = mark.width / 2
    x0, y0, x1, y1 = rect[0] - pad, rect[1] - pad, rect[0] + rect[2] + pad, rect[1] + rect[3] + pad
    pts = mark.points
    if mark.rect is not None:  # grid area
        return _intersection(mark.rect, rect) > 0
    for (ax, ay), (bx, by) in zip(pts, pts[1:]) if len(pts) > 1 else [(pts[0], pts[0])]:
        steps = max(1, int(max(abs(bx - ax), abs(by - ay)) / 4))
        for i in range(steps + 1):
            x, y = ax + (bx - ax) * i / steps, ay + (by - ay) * i / steps
            if x0 < x < x1 and y0 < y < y1:
                return True
    return False


# ------------------------------------------------------------------ classification

SUGGESTIONS = {
    "text_overlap": "Move or resize one text box, or stagger them so one exits before the other enters.",
    "text_occluded": "Raise the text above the panel (layer) or move it outside the panel.",
    "text_straddles_panel": "Place the text fully inside or fully outside the panel edge.",
    "mark_crosses_text": "Reroute the path/marker or move the label so the stroke does not cross the text.",
    "coarse_text_overlap": "Check the frames: text position inside the panel is not measured.",
    "transition_overlap": "None needed if the handover is intended; otherwise end the exit before the entrance.",
    "intentional_overlay": "None: text sits wholly on a panel behind it.",
    "tag_covers_content": "Move the element's parts or labels away from the corner where the illustrative tag is drawn.",
}


def _finding(code, severity, confidence, a, b, ra, rb, window, scene_id, reason):
    return {"code": code, "severity": severity, "confidence": confidence, "scene_id": scene_id,
            "element_ids": [a.element_id, b.element_id], "layers": [a.layer, b.layer],
            "regions": [{"kind": ra.kind, "precision": ra.precision, "label": ra.label},
                        {"kind": rb.kind, "precision": rb.precision, "label": rb.label}],
            "scene_frames": [round(window[0], 2), round(window[1], 2)], "reason": reason,
            "suggestion": SUGGESTIONS[code]}


def _classify(a, b, ra, rb, both_settled, overlap_window, scene_id):
    """One region pair of two different elements, already known to coexist in time."""
    kinds = {ra.kind, rb.kind}
    if "text" not in kinds:
        return None  # graphic-on-graphic layering is a design choice, not a collision
    if ra.kind != "text":
        a, b, ra, rb = b, a, rb, ra  # ra is text
    if rb.kind == "mark":
        if not _mark_hits(rb, ra.rect) or b.layer < a.layer or rb.rect is not None:
            return None  # behind the text, or grid lines under content
        return _finding("mark_crosses_text", "low", "uncertain", a, b, ra, rb, overlap_window, scene_id,
                        f"A stroke/marker of {b.element_id} is painted over the text \"{ra.label}\".")
    area = _intersection(ra.rect, rb.rect)
    if area <= 0:
        return None
    if not both_settled:
        return _finding("transition_overlap", "info", "likely", a, b, ra, rb, overlap_window, scene_id,
                        "The regions overlap only while one element fades out and the other fades in.")
    coarse = "coarse" in (ra.precision, rb.precision)
    if rb.kind == "text":
        if coarse:
            return _finding("coarse_text_overlap", "low", "uncertain", a, b, ra, rb, overlap_window, scene_id,
                            "Text overlaps a panel whose text position is not measured.")
        return _finding("text_overlap", "high", "likely", a, b, ra, rb, overlap_window, scene_id,
                        f"\"{ra.label}\" and \"{rb.label}\" overlap while both are fully visible.")
    # text against a block (panel or diagram part)
    if b.layer > a.layer:
        return _finding("text_occluded", "medium", "likely", a, b, ra, rb, overlap_window, scene_id,
                        f"{b.element_id} is painted in front of the text \"{ra.label}\".")
    if _contains(rb.rect, ra.rect):
        return _finding("intentional_overlay", "info", "likely", a, b, ra, rb, overlap_window, scene_id,
                        f"\"{ra.label}\" sits wholly on {b.element_id}, which is behind it.")
    return _finding("text_straddles_panel", "low", "uncertain", a, b, ra, rb, overlap_window, scene_id,
                    f"\"{ra.label}\" crosses the edge of {b.element_id}.")


def _tag_findings(element: VisualElement, pres: Presence, regs: list[Region], scene_id: str) -> list[dict]:
    """The illustrative tag is painted on top of its own element (VisualCompositionView)."""
    tag = next((r for r in regs if r.role == "tag"), None)
    if tag is None:
        return []
    out = []
    for region in regs:
        if region is tag or region.role == "panel" or region.kind == "mark" or _intersection(tag.rect, region.rect) <= 0:
            continue
        code, severity = ("text_overlap", "high") if region.kind == "text" and region.precision != "coarse" else (
            "tag_covers_content", "medium")
        reason = (f"The illustrative tag \"{tag.label}\" covers \"{region.label}\" of the same element."
                  if region.kind == "text" else f"The illustrative tag \"{tag.label}\" is drawn over part {region.label}.")
        out.append(_finding(code, severity, "likely", element, element, tag, region, (pres.settled, pres.leaving),
                            scene_id, reason))
    return out


def collision_findings(composition: VisualComposition, outline: StoryboardOutline) -> list[dict]:
    """All pairwise findings, including informational ones, with scene-local frame ranges."""
    windows, findings = beat_windows(outline), []
    for scene in composition.scenes:
        beats = windows[scene.scene_id]
        items = [(e, presence(e, beats), regions(e)) for e in scene.elements]
        for element, pres, regs in items:
            findings.extend(_tag_findings(element, pres, regs, scene.scene_id))
        for i, (a, pa, regs_a) in enumerate(items):
            for b, pb, regs_b in items[i + 1:]:
                start, end = max(pa.start, pb.start), min(pa.end, pb.end)
                if end - start <= FADE_FRAMES:
                    continue  # never on screen together
                settled = min(pa.leaving, pb.leaving) - max(pa.settled, pb.settled) > FADE_FRAMES
                window = ((max(pa.settled, pb.settled), min(pa.leaving, pb.leaving)) if settled else (start, end))
                seen = set()
                for ra in regs_a:
                    for rb in regs_b:
                        found = _classify(a, b, ra, rb, settled, window, scene.scene_id)
                        if found and (found["code"], found["regions"][0]["label"], found["regions"][1]["label"]) not in seen:
                            seen.add((found["code"], found["regions"][0]["label"], found["regions"][1]["label"]))
                            findings.append(found)
    return findings


def likely_text_collisions(composition: VisualComposition, outline: StoryboardOutline) -> list[dict]:
    """Findings that justify the stored `possible_text_collision` creative warning."""
    return [f for f in collision_findings(composition, outline) if f["code"] in {"text_overlap", "text_occluded"}]
