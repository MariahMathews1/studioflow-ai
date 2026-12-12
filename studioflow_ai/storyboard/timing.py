"""Deterministic timing: measured narration -> frame-exact scenes and beats. No AI."""

from dataclasses import dataclass
import math
import re
from uuid import UUID

from studioflow_ai.models import ResearchBrief, VideoScript
from studioflow_ai.narration.contracts import NarrationManifest

from .contracts import (
    Beat, ChannelStyle, ReviewFlag, Scene, Storyboard, StoryboardDraft,
)


FPS = 30
MIN_BEAT_FRAMES = 12  # 0.4 s: shorter beats are unreadable flashes.
SEGMENT_TOLERANCE_SECONDS = 0.01
WORD = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*")


class StoryboardTimingError(ValueError):
    """A fixed code for a deterministic rule the draft or inputs violated."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(f"Storyboard timing validation failed: {code}.")


def words(text: str) -> list[str]:
    return [word.replace("’", "'") for word in WORD.findall(text.lower())]


@dataclass(frozen=True)
class SceneWindow:
    segment_id: UUID
    sequence_order: int
    narration_start: float
    narration_end: float
    start_frame: int
    end_frame: int


def total_frames(duration: float) -> int:
    # Round away float noise first so 73.125 s -> ceil(2193.75) = 2194 frames.
    return math.ceil(round(duration * FPS, 6))


def scene_windows(manifest: NarrationManifest) -> list[SceneWindow]:
    """One window per measured segment; each absorbs the pause after its speech."""
    segments = manifest.segments
    duration = manifest.timing.measured_duration_seconds
    pause = manifest.settings.pause_seconds
    if segments[0].start_seconds != 0:
        raise StoryboardTimingError("narration_does_not_start_at_zero")
    for previous, current in zip(segments, segments[1:]):
        if abs(current.start_seconds - previous.end_seconds - pause) > SEGMENT_TOLERANCE_SECONDS:
            raise StoryboardTimingError("narration_pauses_inconsistent")
    if abs(segments[-1].end_seconds - duration) > SEGMENT_TOLERANCE_SECONDS:
        raise StoryboardTimingError("narration_end_mismatch")
    last = total_frames(duration)
    starts = [0] + [round(segment.start_seconds * FPS) for segment in segments[1:]]
    ends = starts[1:] + [last]
    if any(end <= start for start, end in zip(starts, ends)):
        raise StoryboardTimingError("narration_segment_too_short")
    return [SceneWindow(segment.segment_id, segment.sequence_order, segment.start_seconds,
                        segment.end_seconds, start, end)
            for segment, start, end in zip(segments, starts, ends)]


def _cue_index(segment_words: list[str], cue: str, after: int) -> int:
    target = words(cue)
    if not target:
        raise StoryboardTimingError("narration_cue_empty")
    for index in range(after, len(segment_words) - len(target) + 1):
        if segment_words[index:index + len(target)] == target:
            return index
    raise StoryboardTimingError("narration_cue_not_found_in_order")


def _seconds(frame: int) -> float:
    return round(frame / FPS, 3)


def review_flags(storyboard: Storyboard, script: VideoScript, brief: ResearchBrief) -> tuple[ReviewFlag, ...]:
    """Flag visible text whose words appear in neither the narration nor cited claims."""
    texts = {segment.id: segment.narration_text for segment in script.segments}
    claims = {claim.id: claim.statement for claim in brief.claims}
    flags = []
    for scene in storyboard.scenes:
        for beat in scene.beats:
            vocabulary = set(words(texts[scene.segment_id]))
            for claim_id in scene.claim_ids:
                vocabulary.update(words(claims[claim_id]))
            visible = [*beat.on_screen_text, *(e.label for e in beat.graphic_elements if e.label)]
            for text in visible:
                unmatched = tuple(dict.fromkeys(w for w in words(text) if w not in vocabulary))
                if unmatched:
                    flags.append(ReviewFlag(beat_id=beat.beat_id, kind="text_not_in_narration_or_claims",
                                            text=text, unmatched_words=unmatched))
            if beat.is_illustrative_example:
                flags.append(ReviewFlag(beat_id=beat.beat_id, kind="illustrative_example"))
    return tuple(flags)


def assemble_storyboard(
    draft: StoryboardDraft, *, storyboard_id: UUID, script: VideoScript, brief: ResearchBrief,
    manifest: NarrationManifest, style: ChannelStyle,
) -> Storyboard:
    """Validate references and compute every time. Raises StoryboardTimingError."""
    windows = scene_windows(manifest)
    if len(draft.scenes) != len(windows):
        raise StoryboardTimingError("scene_count_must_match_narration_segments")
    segment_claims = {segment.id: set(segment.claim_ids) for segment in script.segments}
    texts = {segment.id: segment.narration_text for segment in script.segments}
    scenes = []
    for number, (draft_scene, window) in enumerate(zip(draft.scenes, windows), start=1):
        if draft_scene.segment_id != window.segment_id:
            raise StoryboardTimingError("scene_segment_order_mismatch")
        if not set(draft_scene.claim_ids) <= segment_claims[window.segment_id]:
            raise StoryboardTimingError("scene_claim_not_cited_by_segment")
        segment_words = words(texts[window.segment_id])
        speech = window.narration_end - window.narration_start
        starts, search = [window.start_frame], 0
        for index, beat in enumerate(draft_scene.beats):
            if not set(beat.claim_ids) <= set(draft_scene.claim_ids):
                raise StoryboardTimingError("beat_claim_not_cited_by_scene")
            position = _cue_index(segment_words, beat.narration_cue, search)
            search = position + 1
            if index:
                offset = window.narration_start + speech * position / len(segment_words)
                starts.append(round(offset * FPS))
        bounds = starts + [window.end_frame]
        if any(end - start < MIN_BEAT_FRAMES for start, end in zip(bounds, bounds[1:])):
            raise StoryboardTimingError("beat_shorter_than_minimum")
        scene_id = f"scene-{number:02d}"
        beats = tuple(Beat(
            **beat.model_dump(), beat_id=f"{scene_id}-beat-{order:02d}", sequence_order=order,
            start_frame=start, end_frame=end, start_seconds=_seconds(start), end_seconds=_seconds(end),
        ) for order, (beat, start, end) in enumerate(zip(draft_scene.beats, bounds, bounds[1:]), start=1))
        scenes.append(Scene(
            scene_id=scene_id, sequence_order=number, segment_id=window.segment_id,
            narration_start_seconds=window.narration_start, narration_end_seconds=window.narration_end,
            start_frame=window.start_frame, end_frame=window.end_frame,
            start_seconds=_seconds(window.start_frame), end_seconds=_seconds(window.end_frame),
            visual_description=draft_scene.visual_description, layout=draft_scene.layout,
            transition_in=draft_scene.transition_in, claim_ids=draft_scene.claim_ids, beats=beats,
        ))
    return Storyboard(
        id=storyboard_id, project_id=script.project_id, workflow_id=manifest.workflow_id,
        script_id=script.id, script_revision=script.revision, script_sha256=manifest.script_sha256,
        narration_fingerprint=manifest.fingerprint, narration_sha256=manifest.narration_sha256,
        narration_duration_seconds=manifest.timing.measured_duration_seconds,
        total_frames=windows[-1].end_frame, title=draft.title, visual_summary=draft.visual_summary,
        style=style, scenes=tuple(scenes),
    )
