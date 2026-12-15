"""Cheap editorial heuristics, never structural verdicts or a visual quality agent."""

from collections import Counter
from typing import Literal

from .contracts import VisualComposition, VisualModel
from .catalog import CANVAS
from .collisions import beat_windows, likely_text_collisions
from .validation import outline_from_storyboard
from studioflow_ai.storyboard.timing import words


WarningCode = Literal["crowded_layout", "possible_text_collision", "excessive_elements", "sparse_beat",
                      "repetitive_layout", "unsupported_visual_requirement", "new_factual_claim_review",
                      "visual_continuity_inconsistency", "stale_continuity_context"]


# Codes recomputed from the composition alone; anything else (continuity) is carried as stored.
COMPUTED_CODES = frozenset({"crowded_layout", "possible_text_collision", "excessive_elements", "sparse_beat",
                            "repetitive_layout", "unsupported_visual_requirement", "new_factual_claim_review"})


class CreativeWarning(VisualModel):
    code: WarningCode
    scene_id: str
    element_id: str | None = None
    beat_id: str | None = None


def _texts(value) -> list[str]:
    if isinstance(value, dict):
        return [text for key, child in value.items()
                for text in ([child] if key in {"text", "label", "title", "caption", "x_label", "y_label"}
                             and isinstance(child, str) else _texts(child))]
    if isinstance(value, list):
        return [text for child in value for text in _texts(child)]
    return []


def creative_warnings(composition: VisualComposition, request) -> tuple[CreativeWarning, ...]:
    warnings = []
    board = {scene.scene_id: scene for scene in request.storyboard.storyboard.scenes}
    narration = {segment.id: segment.narration_text for segment in request.context.script.segments}
    claims = {claim.id: claim.statement for claim in request.context.research.claims}
    signatures = Counter(tuple((e.component.type, e.box.x, e.box.y, e.box.width, e.box.height)
                               for e in scene.elements) for scene in composition.scenes)
    safe = CANVAS["content_safe_area"]
    # Phase 5.6B.1: collisions follow animation presence windows and measured text
    # regions (collisions.py), not "every element visible for the whole beat".
    outline = outline_from_storyboard(request.storyboard.storyboard)
    beats = beat_windows(outline)
    collisions = {scene.scene_id: [] for scene in composition.scenes}
    for finding in likely_text_collisions(composition, outline):
        collisions[finding["scene_id"]].append(finding)
    for scene in composition.scenes:
        source = board[scene.scene_id]
        def add(code, element=None, beat=None):
            warnings.append(CreativeWarning(code=code, scene_id=scene.scene_id,
                                           element_id=element.element_id if element else None,
                                           beat_id=beat.beat_id if beat else None))
        if len(scene.elements) > 8:
            add("excessive_elements")
        signature = tuple((e.component.type, e.box.x, e.box.y, e.box.width, e.box.height) for e in scene.elements)
        if signatures[signature] >= 3:
            add("repetitive_layout")
        if source.transition_in not in {"none", "cut"}:
            add("unsupported_visual_requirement")
        vocabulary = set(words(narration[source.segment_id] + " " + " ".join(claims[c] for c in source.claim_ids)))
        for element in scene.elements:
            texts = _texts(element.component.model_dump(mode="json"))
            if (any(set(words(text)) - vocabulary for text in texts)
                    or element.component.type == "motion_graph" and element.illustrative_label is None):
                add("new_factual_claim_review", element)
        for beat in source.beats:
            # Presence intervals follow the renderer: entrance through last exit.
            number = int(beat.beat_id[-2:])
            active = [e for e in scene.elements if int(e.animations[0].beat_id[-2:]) <= number
                      and not any(s.operation == "exit" and int(s.beat_id[-2:]) < number for s in e.animations)]
            if not active or all(e.component.type == "animated_text" for e in active):
                add("sparse_beat", beat=beat)
            if len(active) > 5 or sum(e.box.width * e.box.height for e in active) > safe["width"] * safe["height"] * 1.6:
                add("crowded_layout", beat=beat)
            start, end = beats[scene.scene_id][beat.beat_id]
            hits = [f for f in collisions[scene.scene_id] if f["scene_frames"][0] < end and start < f["scene_frames"][1]]
            if hits:
                add("possible_text_collision", beat=beat)
            if beat.animation in {"morph", "camera_pan", "camera_zoom"} or beat.asset_requirements:
                add("unsupported_visual_requirement", beat=beat)
    return tuple(warnings)
