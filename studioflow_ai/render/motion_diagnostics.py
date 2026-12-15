"""Rendered motion diagnostics for a prepared production (Phase 5.6B.1). Read-only, advisory.

Classifies every frame-to-frame spike found by `frame_analysis` against what
the production manifest says should happen at that frame:

- ``intentional_cut``: the first frame of a scene (hard cuts are catalog v1);
- ``caption_change``: caption page or word-highlight change in the caption band;
- ``supported_stepped_motion``: the catalog motor's 10-frame rotation step, or
  code typing;
- ``predicted``: matches a composition finding (abrupt fade or marker relay);
- otherwise suspected ``position_jump`` (spike inside ongoing motion),
  ``abrupt_change`` (pop in a still region), or either at a beat boundary.

Flash windows are reported separately. Nothing is modified.
"""

import json
from pathlib import Path

from studioflow_ai.visual.collisions import presence, regions
from studioflow_ai.visual.contracts import StoryboardOutline, VisualComposition
from studioflow_ai.visual.motion_checks import composition_motion_findings
from . import frame_analysis as fa
from .production import PRODUCTION_SCHEMA

SUGGESTIONS = {
    "position_jump": "Inspect the frames around the jump; check easing and step windows of the elements listed.",
    "abrupt_change": "Inspect the frames; add or lengthen an entrance/exit fade for the elements listed.",
    "beat_boundary_discontinuity": "Check that the operation continues smoothly across the beat boundary.",
    "caption_discontinuity": "Inspect caption timing around this frame.",
    "potential_flashing": "Reduce the luminance swing or the number of changes per second (WCAG 2.3.1).",
}


class MotionDiagnosticsError(ValueError):
    pass


def load_manifest(manifest_file: Path) -> tuple[dict, VisualComposition, StoryboardOutline]:
    manifest = json.loads(Path(manifest_file).read_text("utf-8"))
    if manifest.get("schema") != PRODUCTION_SCHEMA:
        raise MotionDiagnosticsError("Not a prepared production manifest.")
    return (manifest, VisualComposition.model_validate(manifest["visual"]["composition"]),
            StoryboardOutline.model_validate(manifest["visual"]["outline"]))


def _where(manifest: dict, frame: int) -> tuple[dict, dict]:
    scene = next(s for s in manifest["scenes"] if s["start_frame"] <= frame < s["end_frame"])
    beat = next(b for b in scene["beats"] if b["start_frame"] <= frame < b["end_frame"])
    return scene, beat


def _overlaps(a, b) -> bool:
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def analyse_video(video: Path, manifest_file: Path, *, frames: list[bytes] | None = None) -> dict:
    manifest, composition, outline = load_manifest(manifest_file)
    frames = frames if frames is not None else fa.decode(Path(video))
    total = manifest["video"]["duration_in_frames"]
    if len(frames) != total:
        raise MotionDiagnosticsError(f"The video has {len(frames)} decoded frames; the manifest expects {total}.")
    diffs = fa.cell_diffs(frames)
    cuts = {s["start_frame"] for s in manifest["scenes"]}
    caption_marks = {f for c in manifest["captions"]["items"] for f in (c["start_frame"], c["end_frame"])}
    caption_marks |= {round(w["start_seconds"] * manifest["video"]["fps"]) for c in manifest["captions"]["items"]
                      for w in c.get("words", [])}
    scenes = {s.scene_id: s for s in composition.scenes}
    beat_frames = {s["scene_id"]: {b["beat_id"]: (b["start_frame"] - s["start_frame"], b["end_frame"] - s["start_frame"])
                                   for b in s["beats"]} for s in manifest["scenes"]}
    predicted = composition_motion_findings(composition, outline)

    events, findings = [], []
    for spike in fa.spikes(diffs):
        i = spike["frame"]
        visual = [c for c in spike["cells"] if not fa.is_caption_cell(c)]
        caption = [c for c in spike["cells"] if fa.is_caption_cell(c)]
        scene_row, beat_row = _where(manifest, i)
        local = i - scene_row["start_frame"]
        # A scene cut changes the backdrop beneath captions too. Classify it once
        # before inspecting caption cells; intra-scene changes still need a boundary.
        if i in cuts:
            events.append({"frame": i, "class": "intentional_cut", "scene_id": scene_row["scene_id"], "peak": spike["peak"]})
            continue
        if caption:
            near = any(abs(i - m) <= 1 for m in caption_marks)
            if near:
                events.append({"frame": i, "class": "caption_change", "peak": spike["peak"]})
            else:
                findings.append(_rendered("caption_discontinuity", "low", scene_row, beat_row, i, [], caption, spike,
                                          "A caption-band change with no caption page or word boundary nearby."))
        if not visual:
            continue
        rect = fa.cells_rect(visual)
        present = []
        for element in scenes[scene_row["scene_id"]].elements:
            pres = presence(element, beat_frames[scene_row["scene_id"]])
            if pres.start - 1 <= local <= pres.end + 1 and _overlaps(
                    rect, (element.box.x, element.box.y, element.box.width, element.box.height)):
                present.append(element)
        ids = [e.element_id for e in present]
        stepped = [e for e in present if e.component.type == "technical_diagram" and local % fa.STEP_PERIOD == 0
                   and any(p.kind == "motor" for p in e.component.parts)]
        typing = [e for e in present if e.component.type == "code_snippet"
                  and any(s.operation == "type" for s in e.animations)]
        match = [f for f in predicted if f["scene_id"] == scene_row["scene_id"]
                 and f["scene_frames"][0] - 2 <= local <= f["scene_frames"][1] + 2 and set(f["element_ids"]) & set(ids)]
        if stepped or typing:
            events.append({"frame": i, "class": "supported_stepped_motion", "element_ids": [e.element_id for e in stepped + typing]})
        elif match:
            events.append({"frame": i, "class": "predicted", "codes": sorted({f["code"] for f in match}), "element_ids": ids})
        elif abs(local - beat_frames[scene_row["scene_id"]][beat_row["beat_id"]][0]) <= 1:
            findings.append(_rendered("beat_boundary_discontinuity", "medium", scene_row, beat_row, i, ids, visual, spike,
                                      "A sudden change exactly at a beat boundary, outside a scene cut."))
        elif spike["moving"]:
            findings.append(_rendered("position_jump", "medium", scene_row, beat_row, i, ids, visual, spike,
                                      "A single-frame jump in the middle of ongoing motion."))
        else:
            findings.append(_rendered("abrupt_change", "medium", scene_row, beat_row, i, ids, visual, spike,
                                      "A single-frame change in an otherwise still region (pop or abrupt opacity)."))

    luminance = fa.region_luminance(frames)
    for region, series in luminance.items():
        for start, end, count in fa.flash_windows(fa.flash_transitions(series)):
            scene_row, beat_row = _where(manifest, start)
            findings.append({"code": "potential_flashing", "severity": "high", "confidence": "uncertain",
                             "scene_id": scene_row["scene_id"], "beat_id": beat_row["beat_id"], "element_ids": [],
                             "frames": [start, end], "region": region,
                             "reason": f"{count} luminance transitions within 30 frames ({count // 2} flashes) in region {region}.",
                             "suggestion": SUGGESTIONS["potential_flashing"]})
    counts: dict[str, int] = {}
    for event in events:
        counts[event["class"]] = counts.get(event["class"], 0) + 1
    return {"frames": len(frames), "thresholds": {"spike_min": fa.SPIKE_MIN, "spike_ratio": fa.SPIKE_RATIO,
                                                  "moving": fa.MOVING, "flash_delta": fa.FLASH_DELTA,
                                                  "flash_max_transitions_per_30_frames": fa.FLASH_MAX_TRANSITIONS},
            "luminance_range": [round(min(luminance["full"]), 4), round(max(luminance["full"]), 4)],
            "expected_events": counts, "events": events, "findings": findings}


def _rendered(code, severity, scene_row, beat_row, frame, ids, cells, spike, reason):
    return {"code": code, "severity": severity, "confidence": "uncertain", "scene_id": scene_row["scene_id"],
            "beat_id": beat_row["beat_id"], "element_ids": ids, "frames": [frame - 1, frame],
            "canvas_rect": [round(v) for v in fa.cells_rect(cells)], "peak_change": spike["peak"],
            "reason": reason, "suggestion": SUGGESTIONS[code]}
