"""Plan, generate, verify and load caption tracks for an approved, intact narration."""

from collections.abc import Callable
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import shutil
from tempfile import mkdtemp

from pydantic import ValidationError

from studioflow_ai.storyboard.service import StoryboardInputs

from .alignment import align_segment, build_captions, script_tokens, to_srt
from .contracts import CaptionGrouping, CaptionStyle, CaptionTrack, SegmentAlignment
from .recognizer import CaptionError, WordRecognizer, whisper_cache_dir, WHISPER_MODEL


class ExistingCaptionsError(CaptionError):
    message = ("An existing caption directory is incomplete or was modified. It was left "
               "untouched; inspect it or regenerate with --force.")


def _sha(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def captions_root(data_dir: Path, inputs: StoryboardInputs) -> Path:
    manifest = inputs.manifest
    return (Path(data_dir) / "captions" / str(manifest.project_id) / str(manifest.script_id)
            / f"r{manifest.script_revision}" / manifest.fingerprint)


def plan_captions(data_dir: Path, inputs: StoryboardInputs, grouping: CaptionGrouping,
                  style: CaptionStyle, *, model_dir: Path | None = None) -> dict:
    """No model load, recognition, or writes."""
    manifest = inputs.manifest
    root = captions_root(data_dir, inputs)
    model_file = Path(model_dir or whisper_cache_dir()) / f"{WHISPER_MODEL}.pt"
    return {
        "mode": "plan", "recognition_performed": False, "storage_writes": False,
        "project_id": str(manifest.project_id), "workflow_id": str(manifest.workflow_id),
        "script_id": str(manifest.script_id), "script_revision": manifest.script_revision,
        "script_sha256": manifest.script_sha256, "narration_fingerprint": manifest.fingerprint,
        "narration_sha256": manifest.narration_sha256,
        "narration_duration_seconds": manifest.timing.measured_duration_seconds,
        "identity_checks": "passed (workflow, script revision, script hash, approval, audio hashes)",
        "segments": [{
            "segment_id": str(s.segment_id), "sequence_order": s.sequence_order, "audio_file": s.file,
            "offset_seconds": s.start_seconds, "duration_seconds": s.measured_duration_seconds,
            "script_words": len(script_tokens(s.narration_text)),
        } for s in manifest.segments],
        "recognizer": {"provider": "openai-whisper", "model": WHISPER_MODEL,
                       "model_file": str(model_file), "model_file_present": model_file.is_file(),
                       "network": "never during generate; only the download-model command"},
        "grouping": grouping.model_dump(mode="json", exclude={"schema_version"}),
        "style": style.model_dump(mode="json", exclude={"schema_version"}),
        "output_root": str(root),
        "existing_outputs": sorted(str(p.parent) for p in root.glob("*/captions.json")) if root.is_dir() else [],
    }


def load_track(directory: Path) -> CaptionTrack:
    try:
        track = CaptionTrack.model_validate_json((Path(directory) / "captions.json").read_text("utf-8"))
        intact = _sha(Path(directory) / track.srt_file) == track.srt_sha256
    except (OSError, UnicodeError, ValidationError):
        intact = False
    if not intact:
        raise ExistingCaptionsError()
    return track


def generate_captions(
    data_dir: Path, inputs: StoryboardInputs, recognizer: WordRecognizer, *,
    grouping: CaptionGrouping, style: CaptionStyle, force: bool = False,
    now: Callable[[], datetime] | None = None,
) -> tuple[CaptionTrack, Path, bool]:
    """Return (track, directory, reused). Recognizes each measured segment file once."""
    manifest = inputs.manifest
    provenance = recognizer.provenance()
    identity = {"narration_sha256": manifest.narration_sha256, "script_sha256": manifest.script_sha256,
                "recognizer": provenance.model_dump(mode="json"),
                "grouping": grouping.model_dump(mode="json"), "style": style.model_dump(mode="json")}
    fingerprint = sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:16]
    root = captions_root(data_dir, inputs)
    destination = root / fingerprint
    if destination.exists() and not force:
        return load_track(destination), destination, True

    duration = manifest.timing.measured_duration_seconds
    aligned, summaries, warnings = [], [], []
    for segment in manifest.segments:
        audio = inputs.narration_directory / segment.file
        try:
            intact = _sha(audio) == segment.sha256
        except OSError:
            intact = False
        if not intact:
            raise CaptionError("A narration segment file changed after verification. Nothing was saved.")
        result = align_segment(segment.segment_id, segment.narration_text, recognizer.recognize(audio),
                               segment.measured_duration_seconds,
                               low_confidence=grouping.low_confidence_threshold)
        warnings.extend(result.warnings)
        aligned.append((segment.segment_id, segment.sequence_order, segment.start_seconds, result.words))
        counts = {source: sum(w.source == source for w in result.words)
                  for source in ("recognized", "partial_match", "interpolated")}
        confidences = [w.confidence for w in result.words if w.confidence is not None]
        summaries.append(SegmentAlignment(
            segment_id=segment.segment_id, segment_order=segment.sequence_order,
            offset_seconds=segment.start_seconds, duration_seconds=segment.measured_duration_seconds,
            audio_file=segment.file, audio_sha256=segment.sha256, script_word_count=len(result.words),
            recognized_word_count=result.recognized_word_count, recognized_words=counts["recognized"],
            partial_words=counts["partial_match"], interpolated_words=counts["interpolated"],
            mean_confidence=round(sum(confidences) / len(confidences), 4) if confidences else None,
            status=("aligned" if counts["recognized"] == len(result.words)
                    else "estimated" if counts["interpolated"] == len(result.words)
                    else "partially_estimated"),
        ))
    captions = build_captions(aligned, grouping, max_lines=style.max_lines, duration=duration)
    srt = to_srt(captions)
    statuses = {summary.status for summary in summaries}
    sync = ("word_level_recognized" if statuses == {"aligned"}
            else "estimated" if statuses == {"estimated"} else "partially_estimated")
    try:
        track = CaptionTrack(
            fingerprint=fingerprint, generated_at=(now or (lambda: datetime.now(timezone.utc)))(),
            project_id=manifest.project_id, workflow_id=manifest.workflow_id, script_id=manifest.script_id,
            script_revision=manifest.script_revision, script_sha256=manifest.script_sha256,
            narration_fingerprint=manifest.fingerprint, narration_sha256=manifest.narration_sha256,
            narration_duration_seconds=duration, total_frames=math.ceil(round(duration * 30, 6)),
            recognizer=provenance, grouping=grouping, style=style, segments=tuple(summaries),
            captions=tuple(captions), warnings=tuple(warnings), sync_status=sync,
            srt_sha256=sha256(srt.encode("utf-8")).hexdigest(),
        )
    except ValidationError:
        raise CaptionError("Caption timeline validation failed; no captions were saved.") from None

    temporary = None
    try:
        root.mkdir(parents=True, exist_ok=True)
        temporary = Path(mkdtemp(prefix=f".{fingerprint}-", dir=root))
        (temporary / "captions.srt").write_text(srt, encoding="utf-8")
        (temporary / "captions.json").write_text(track.model_dump_json(indent=2) + "\n", encoding="utf-8")
        if destination.exists():
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            destination.rename(root / f"{fingerprint}.superseded-{stamp}")
        temporary.rename(destination)
        temporary = None
    except OSError:
        raise CaptionError("The caption files could not be saved.") from None
    finally:
        if temporary is not None:
            shutil.rmtree(temporary, ignore_errors=True)
    return track, destination, False


def summarize(track: CaptionTrack, directory: Path, *, limit: int | None = 8) -> dict:
    captions = track.captions if limit is None else track.captions[:limit]
    return {
        "captions_json": str((directory / "captions.json").resolve()),
        "captions_srt": str((directory / track.srt_file).resolve()),
        "fingerprint": track.fingerprint, "script_id": str(track.script_id),
        "script_revision": track.script_revision, "narration_fingerprint": track.narration_fingerprint,
        "recognizer": f"{track.recognizer.provider}:{track.recognizer.model}",
        "sync_status": track.sync_status, "caption_count": len(track.captions),
        "segments": [s.model_dump(mode="json", include={"segment_order", "status", "recognized_words",
                                                         "partial_words", "interpolated_words",
                                                         "mean_confidence"}) for s in track.segments],
        "warning_count": len(track.warnings),
        "warnings": [w.model_dump(mode="json", exclude={"schema_version"}) for w in track.warnings],
        "captions": [{"id": c.caption_id, "start": c.start_seconds, "end": c.end_seconds,
                      "lines": list(c.lines), "timing": c.timing_source} for c in captions],
        "review_status": track.review_status, "sync_note": track.sync_note,
    }
