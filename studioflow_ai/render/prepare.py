"""Prepare verified production files for the Remotion renderer (read-only on originals).

Loads the saved script/approval/narration (hash-checked), the storyboard result and
the caption track, verifies they describe the same script snapshot and narration,
then writes a renderer manifest and a hash-checked narration copy to a separate,
Git-ignored folder. Original production files are only read.
"""

from datetime import datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import shutil
from tempfile import mkdtemp
from uuid import UUID

from studioflow_ai.captions import CaptionError, CaptionTrack, load_track
from studioflow_ai.captions.service import captions_root
from studioflow_ai.narration.contracts import AI_NARRATION_NOTICE
from studioflow_ai.storyboard.contracts import StoryboardResult
from studioflow_ai.storyboard.service import (
    StoryboardError, StoryboardInputs, list_executions, load_result, production_directory,
)


MANIFEST_SCHEMA = "studioflow.render-manifest.v1"
DEFAULT_OUTPUT = Path("renderer/public/prepared/current")
STATIC_PREFIX = "prepared/current"  # staticFile() path inside the renderer public dir.
SURFACE = "#1E293B"


class RenderPreparationError(Exception):
    message = ("The storyboard, captions and narration do not describe the same verified script "
               "and audio. Nothing was prepared.")

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)


def _sha(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_storyboard(data_dir: Path, inputs: StoryboardInputs, execution_id: UUID) -> StoryboardResult:
    directory = production_directory(data_dir, inputs.manifest)
    entry = next((e for e in list_executions(directory) if e.get("execution_id") == str(execution_id)), None)
    if entry is None or entry["status"] != "completed":
        raise RenderPreparationError("The storyboard execution is missing, failed, or incomplete.")
    try:
        return load_result(Path(entry["directory"]) / "storyboard.json")
    except StoryboardError:
        raise RenderPreparationError("The storyboard file is invalid.") from None


def load_captions(data_dir: Path, inputs: StoryboardInputs, fingerprint: str) -> CaptionTrack:
    try:
        return load_track(captions_root(data_dir, inputs) / fingerprint)
    except CaptionError:
        raise RenderPreparationError("The caption files are missing, invalid, or modified.") from None


def verify_identity(inputs: StoryboardInputs, storyboard: StoryboardResult, captions: CaptionTrack) -> None:
    manifest = inputs.manifest
    expected = (manifest.project_id, manifest.workflow_id, manifest.script_id, manifest.script_revision,
                manifest.script_sha256, manifest.fingerprint, manifest.narration_sha256)
    board = storyboard.storyboard
    if (board.project_id, board.workflow_id, board.script_id, board.script_revision, board.script_sha256,
            board.narration_fingerprint, board.narration_sha256) != expected:
        raise RenderPreparationError()
    if (captions.project_id, captions.workflow_id, captions.script_id, captions.script_revision,
            captions.script_sha256, captions.narration_fingerprint, captions.narration_sha256) != expected:
        raise RenderPreparationError()
    frames = math.ceil(round(manifest.timing.measured_duration_seconds * 30, 6))
    if not board.total_frames == captions.total_frames == frames:
        raise RenderPreparationError("Storyboard, captions and narration disagree on total frames.")
    if [s.audio_sha256 for s in captions.segments] != [s.sha256 for s in manifest.segments]:
        raise RenderPreparationError("Captions were aligned to different segment audio.")
    if [s.segment_id for s in board.scenes] != [s.segment_id for s in manifest.segments]:
        raise RenderPreparationError("Storyboard scenes do not follow the narration segments.")


def build_manifest(inputs: StoryboardInputs, storyboard: StoryboardResult, captions: CaptionTrack,
                   *, caption_fingerprint: str) -> dict:
    manifest, board, style = inputs.manifest, storyboard.storyboard, storyboard.storyboard.style
    area = lambda rect: {"x": rect.x, "y": rect.y, "width": rect.width, "height": rect.height}  # noqa: E731
    return {
        "schema": MANIFEST_SCHEMA,
        "identity": {
            "project_id": str(manifest.project_id), "workflow_id": str(manifest.workflow_id),
            "script_id": str(manifest.script_id), "script_revision": manifest.script_revision,
            "script_sha256": manifest.script_sha256, "narration_fingerprint": manifest.fingerprint,
            "narration_sha256": manifest.narration_sha256, "storyboard_id": str(board.id),
            "storyboard_execution_id": str(storyboard.execution_id),
            "caption_fingerprint": caption_fingerprint, "captions_srt_sha256": captions.srt_sha256,
        },
        "video": {"width": style.width, "height": style.height, "fps": board.fps,
                  "duration_in_frames": board.total_frames,
                  "narration_duration_seconds": manifest.timing.measured_duration_seconds},
        "audio": {"file": f"{STATIC_PREFIX}/narration.wav", "sha256": manifest.narration_sha256,
                  "voice": manifest.settings.voice, "model": manifest.model.model},
        "style": {"background": style.background, "surface": SURFACE, "primary": style.primary,
                  "secondary": style.secondary, "accent": style.accent, "text": style.text,
                  "muted": style.muted},
        "safe_areas": {"content": area(style.content_safe_area), "captions": area(style.caption_reserved_area),
                       "platform_ui_bottom_px": style.platform_ui_reserved_bottom_px},
        "scenes": [{
            "scene_id": s.scene_id, "sequence_order": s.sequence_order, "segment_id": str(s.segment_id),
            "start_frame": s.start_frame, "end_frame": s.end_frame, "layout": s.layout,
            "transition_in": s.transition_in, "visual_description": s.visual_description,
            "narration_start_seconds": s.narration_start_seconds, "narration_end_seconds": s.narration_end_seconds,
            "beats": [{
                "beat_id": b.beat_id, "start_frame": b.start_frame, "end_frame": b.end_frame,
                "component": b.component, "animation": b.animation, "on_screen_text": list(b.on_screen_text),
                "visual_description": b.visual_description, "motion": b.motion,
                "is_illustrative_example": b.is_illustrative_example,
            } for b in s.beats],
        } for s in board.scenes],
        "captions": {
            "sync_status": captions.sync_status,
            "style": {"font_family": captions.style.font_family, "font_weight": captions.style.font_weight,
                      "font_px": captions.style.font_px, "text_color": captions.style.text_color,
                      "active_word_color": captions.style.active_word_color, "max_lines": captions.style.max_lines,
                      "area": area(captions.style.area)},
            "estimated_word_count": sum(w.timing_source != "recognized" for c in captions.captions for w in c.words),
            "warning_count": len(captions.warnings),
            "items": [{
                "caption_id": c.caption_id, "segment_order": c.segment_order, "text": c.text,
                "lines": list(c.lines), "start_frame": c.start_frame, "end_frame": c.end_frame,
                "start_seconds": c.start_seconds, "end_seconds": c.end_seconds, "timing_source": c.timing_source,
                "words": [{"text": w.text, "start_seconds": w.start_seconds, "end_seconds": w.end_seconds,
                           "timing_source": w.timing_source} for w in c.words],
            } for c in captions.captions],
        },
        "provenance": {
            "storyboard_review_status": storyboard.review_status,
            "storyboard_is_simulated": storyboard.is_simulated,
            "captions_review_status": captions.review_status,
            "narration_notice": AI_NARRATION_NOTICE,
            "publication_status": "not_authorized",
            "prepared_at": datetime.now(timezone.utc).isoformat(),
        },
    }


def prepare_render_assets(data_dir: Path, inputs: StoryboardInputs, *, storyboard_execution_id: UUID,
                          caption_fingerprint: str, output: Path = DEFAULT_OUTPUT) -> dict:
    storyboard = load_storyboard(data_dir, inputs, storyboard_execution_id)
    captions = load_captions(data_dir, inputs, caption_fingerprint)
    verify_identity(inputs, storyboard, captions)
    payload = build_manifest(inputs, storyboard, captions, caption_fingerprint=caption_fingerprint)
    source_audio = inputs.narration_directory / inputs.manifest.narration_file
    output = Path(output)
    temporary = None
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = Path(mkdtemp(prefix=".prepare-", dir=output.parent))
        shutil.copyfile(source_audio, temporary / "narration.wav")
        if _sha(temporary / "narration.wav") != inputs.manifest.narration_sha256:
            raise RenderPreparationError("The narration copy does not match its recorded hash.")
        (temporary / "render-manifest.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        # The prepared folder is a disposable derived copy; replace it as a whole.
        if output.exists():
            shutil.rmtree(output)
        temporary.rename(output)
        temporary = None
    except OSError:
        raise RenderPreparationError("Renderer assets could not be written.") from None
    finally:
        if temporary is not None:
            shutil.rmtree(temporary, ignore_errors=True)
    return {
        "prepared_directory": str(output.resolve()),
        "manifest_file": str((output / "render-manifest.json").resolve()),
        "audio_file": str((output / "narration.wav").resolve()),
        "identity": payload["identity"], "video": payload["video"],
        "scenes": len(payload["scenes"]), "beats": sum(len(s["beats"]) for s in payload["scenes"]),
        "captions": len(payload["captions"]["items"]), "caption_sync_status": captions.sync_status,
        "estimated_caption_words": payload["captions"]["estimated_word_count"],
        "originals_modified": False,
    }
