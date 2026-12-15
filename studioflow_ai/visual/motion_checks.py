"""Composition-level motion diagnostics (Phase 5.6B.1). Pure, deterministic, advisory.

These checks read the composition and the storyboard outline only; they predict
motion problems exactly from animation windows (the renderer's own timing rules)
before anything is rendered. Rendered-frame checks live in
`studioflow_ai/render/motion_diagnostics.py`.
"""

import math

from .collisions import beat_windows, presence, step_window
from .contracts import StoryboardOutline, VisualComposition

MIN_FADE_FRAMES = 3          # a full opacity change faster than this reads as a pop
MAX_MOVE_PX_PER_FRAME = 40   # mean marker speed; eased peaks are higher
MAX_TRACE_PX_PER_FRAME = 80  # mean drawing speed of a traced stroke
EMPTY_START_FRAMES = 6       # a scene should show something within ~0.2 s of its cut
HANDOVER_FRAMES = 2          # marker relay: one exits as the next appears ...
HANDOVER_PX = 80             # ... near where the first one stopped

SUGGESTIONS = {
    "abrupt_fade": "Lengthen the entrance/exit window to at least 3 frames (0.1 s).",
    "abrupt_appearance": "Add a short `enter` step before `move_along_path` so the marker fades in.",
    "fast_motion": "Lengthen the motion window or shorten the path so the movement can be followed.",
    "empty_scene_start": "Start an entrance at the scene's first frame, or let established content begin already visible.",
    "marker_handover": "None if the relay is intended (e.g. a reflected pulse); otherwise add a short enter/exit fade.",
}


def _length(points) -> float:
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:]))


def _finding(code, severity, confidence, scene_id, element_ids, frames, reason):
    return {"code": code, "severity": severity, "confidence": confidence, "scene_id": scene_id,
            "element_ids": element_ids, "scene_frames": [round(frames[0], 2), round(frames[1], 2)],
            "reason": reason, "suggestion": SUGGESTIONS[code]}


def composition_motion_findings(composition: VisualComposition, outline: StoryboardOutline) -> list[dict]:
    windows, out = beat_windows(outline), []
    for scene in composition.scenes:
        beats = windows[scene.scene_id]
        first_visible = math.inf
        for element in scene.elements:
            pres = presence(element, beats)
            first_visible = min(first_visible, pres.start)
            first = element.animations[0]
            for step in element.animations:  # the entrance fade and the exit fade
                if (step is first and step.operation in {"enter", "build"}) or step.operation == "exit":
                    start, end = step_window(step, beats)
                    if end - start < MIN_FADE_FRAMES:
                        out.append(_finding("abrupt_fade", "medium", "likely", scene.scene_id, [element.element_id],
                                            (start, end), f"{step.operation} of {element.element_id} changes opacity "
                                            f"fully in {end - start:.1f} frames."))
            comp = element.component
            if comp.type == "moving_object" and not any(s.operation == "enter" for s in element.animations):
                out.append(_finding("abrupt_appearance", "low", "likely", scene.scene_id, [element.element_id],
                                    (pres.start, pres.start + 1), f"{element.element_id} appears at full opacity "
                                    "(no enter step; allowed by the catalog)."))
            box = element.box
            to_px = lambda p: (box.x + p.x * box.width, box.y + p.y * box.height)  # noqa: E731
            for step in element.animations:
                start, end = step_window(step, beats)
                if step.operation == "move_along_path" and comp.type == "moving_object" and len(comp.path) > 1:
                    pts = [to_px(p) for p in comp.path] + ([to_px(comp.path[0])] if comp.closed else [])
                    speed, limit = _length(pts) / (end - start), MAX_MOVE_PX_PER_FRAME
                elif step.operation == "trace" and comp.type == "path_tracing":
                    pts = [to_px(p) for p in comp.points] + ([to_px(comp.points[0])] if comp.closed else [])
                    speed, limit = _length(pts) / (end - start), MAX_TRACE_PX_PER_FRAME
                else:
                    continue
                if speed > limit:
                    out.append(_finding("fast_motion", "low", "uncertain", scene.scene_id, [element.element_id],
                                        (start, end), f"{step.operation} averages {speed:.0f} px/frame "
                                        f"(advisory limit {limit})."))
        out = _handovers(out, scene, beats)
        if first_visible > EMPTY_START_FRAMES:
            out.append(_finding("empty_scene_start", "low", "likely", scene.scene_id, [], (0, first_visible),
                                f"Nothing is drawn for the first {first_visible:.0f} frames after the cut."))
    return out


def _handovers(findings: list[dict], scene, beats) -> list[dict]:
    """A marker that exits quickly as another marker appears where it stopped is a relay, not a pop."""
    markers = {e.element_id: e for e in scene.elements if e.component.type == "moving_object"}

    def end_point(e):
        b, p = e.box, e.component.path[-1]
        return b.x + p.x * b.width, b.y + p.y * b.height

    def start_point(e):
        b, p = e.box, e.component.path[0]
        return b.x + p.x * b.width, b.y + p.y * b.height
    pairs = []
    for a in markers.values():
        exit_step = next((s for s in a.animations if s.operation == "exit"), None)
        if exit_step is None:
            continue
        leave = step_window(exit_step, beats)
        for b in markers.values():
            if b is a or any(s.operation == "enter" for s in b.animations):
                continue
            appear = presence(b, beats).start
            if abs(appear - leave[0]) <= HANDOVER_FRAMES and math.dist(end_point(a), start_point(b)) <= HANDOVER_PX:
                pairs.append((a.element_id, b.element_id, appear, math.dist(end_point(a), start_point(b))))
    if not pairs:
        return findings
    involved = {x for a, b, *_ in pairs for x in (a, b)}
    kept = [f for f in findings if not (f["scene_id"] == scene.scene_id and f["code"] in {"abrupt_fade", "abrupt_appearance"}
                                        and set(f["element_ids"]) <= involved)]
    for a, b, frame, gap in pairs:
        kept.append(_finding("marker_handover", "info", "likely", scene.scene_id, [a, b], (frame, frame + 2),
                             f"{a} hands over to {b} {gap:.0f} px from where it stopped (relay, e.g. a reflection)."))
    return kept
