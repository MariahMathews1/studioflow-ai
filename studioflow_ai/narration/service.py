"""Plan, sample, and generate narration from an approved saved script revision."""

from collections.abc import Callable
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import mkdtemp
from uuid import UUID
import wave

from pydantic import ValidationError

from studioflow_ai.storage import WorkspaceRepository

from .approval import ApprovalRequiredError, find_approval, load_saved_script, script_sha256
from .contracts import (
    AI_NARRATION_NOTICE, TARGET_MAX_SECONDS, TARGET_MIN_SECONDS, NarrationManifest,
    NarrationSettings, SegmentAudio, TimingReport,
)
from .providers import NarrationError, NarrationProvider, NarrationProviderError


DEFAULT_SAMPLE_TEXT = (
    "Hello! This is a short StudioFlow voice sample, used only to check the voice "
    "and speaking speed before narration is produced."
)
TIMING_TOLERANCE_SECONDS = 0.05


class FFprobeError(NarrationError):
    message = "FFprobe could not measure the audio duration. No narration was saved."


class ExistingOutputError(NarrationError):
    message = ("An existing narration directory is incomplete or was modified. It was left "
               "untouched; inspect it or regenerate with --force.")


def measure_duration(path: Path, ffprobe: str = "ffprobe") -> float:
    try:
        completed = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            capture_output=True, text=True, timeout=30, check=False,
        )
        duration = float(completed.stdout.strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        raise FFprobeError() from None
    if completed.returncode != 0 or not duration >= 0:
        raise FFprobeError()
    return duration


def _file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _write_wav(path: Path, frames: list[bytes], sample_rate: int) -> None:
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        for chunk in frames:
            output.writeframes(chunk)


def timing_report(measured: float, estimated: float, target: float) -> TimingReport:
    status = ("too_short" if measured < TARGET_MIN_SECONDS
              else "too_long" if measured > TARGET_MAX_SECONDS else "within_target")
    return TimingReport(
        measured_duration_seconds=round(measured, 3), estimated_duration_seconds=round(estimated, 3),
        script_target_seconds=target, fits_target=status == "within_target", status=status,
    )


def narration_root(data_dir: Path, project_id: UUID, script_id: UUID, revision: int) -> Path:
    return Path(data_dir) / "narration" / str(project_id) / str(script_id) / f"r{revision}"


def plan_narration(
    repository: WorkspaceRepository, data_dir: Path, *, workflow_id: UUID, script_id: UUID,
    revision: int, settings: NarrationSettings,
) -> dict:
    """Describe what would be narrated. Loads no speech model and writes nothing."""
    run, script = load_saved_script(repository, workflow_id, script_id, revision)
    approval = find_approval(data_dir, run, script)
    root = narration_root(data_dir, script.project_id, script.id, script.revision)
    existing = sorted(str(path.parent) for path in root.glob("*/narration.json")) if root.is_dir() else []
    words = sum(len(segment.narration_text.split()) for segment in script.segments)
    return {
        "workflow_id": str(workflow_id), "project_id": str(script.project_id),
        "script_id": str(script.id), "script_revision": script.revision,
        "script_sha256": script_sha256(script), "title": script.title,
        "workflow_status": run.result.status.value,
        "fact_check_outcome": run.result.factchecking.outcome if run.result.factchecking else None,
        "is_simulated": run.result.is_simulated, "input_is_synthetic": run.result.input_is_synthetic,
        "approval": approval.model_dump(mode="json") if approval else None,
        "ready_to_generate": approval is not None,
        "settings": settings.model_dump(mode="json", exclude={"schema_version"}),
        "segments": [{
            "sequence_order": segment.sequence_order, "segment_id": str(segment.id),
            "word_count": len(segment.narration_text.split()),
            "estimated_duration_seconds": segment.estimated_duration_seconds,
            "narration_text": segment.narration_text,
        } for segment in script.segments],
        "word_count": words,
        "estimated_duration_seconds": round(script.estimated_speech_duration_seconds, 3),
        "target_range_seconds": [TARGET_MIN_SECONDS, TARGET_MAX_SECONDS],
        "existing_narration_directories": existing,
        "notice": "Plan only: no speech model loaded and nothing written. " + AI_NARRATION_NOTICE,
    }


def generate_sample(
    data_dir: Path, provider: NarrationProvider, settings: NarrationSettings, *,
    text: str = DEFAULT_SAMPLE_TEXT, ffprobe: str = "ffprobe",
) -> dict:
    """A short voice check; not production narration and needs no script approval."""
    text = text.strip()
    if not text or len(text) > 400:
        raise NarrationError("Sample text must contain 1–400 characters.")
    provenance = provider.provenance()
    speech = provider.synthesize(text, voice=settings.voice, speed=settings.speed)
    if speech.sample_rate != provenance.sample_rate or not speech.pcm:
        raise NarrationProviderError()
    key = sha256(json.dumps([text, settings.model_dump(mode="json"),
                             provenance.model_dump(mode="json")], sort_keys=True).encode()).hexdigest()[:8]
    directory = Path(data_dir) / "narration" / "samples"
    path = directory / f"{settings.voice}-{settings.speed:g}x-{key}.wav"
    try:
        directory.mkdir(parents=True, exist_ok=True)
        _write_wav(path, [speech.pcm], speech.sample_rate)
    except OSError:
        raise NarrationError("The voice sample could not be saved.") from None
    return {"sample_file": str(path), "measured_duration_seconds": round(measure_duration(path, ffprobe), 3),
            "text": text, "settings": settings.model_dump(mode="json", exclude={"schema_version"}),
            "model": provenance.model_dump(mode="json", exclude={"schema_version"}),
            "ai_generated": True, "notice": AI_NARRATION_NOTICE}


def _load_existing(directory: Path) -> NarrationManifest:
    try:
        manifest = NarrationManifest.model_validate_json(
            (directory / "narration.json").read_text(encoding="utf-8"))
        intact = _file_sha256(directory / manifest.narration_file) == manifest.narration_sha256 and all(
            _file_sha256(directory / segment.file) == segment.sha256 for segment in manifest.segments)
    except (OSError, UnicodeError, ValidationError):
        intact = False
    if not intact:
        raise ExistingOutputError()
    return manifest


def load_narration(directory: Path) -> NarrationManifest:
    """Load a saved narration only if narration.json and every audio hash are intact."""
    return _load_existing(Path(directory))


def generate_narration(
    repository: WorkspaceRepository, data_dir: Path, provider: NarrationProvider, *,
    workflow_id: UUID, script_id: UUID, revision: int, settings: NarrationSettings,
    force: bool = False, ffprobe: str = "ffprobe",
    now: Callable[[], datetime] | None = None,
) -> tuple[NarrationManifest, Path, bool]:
    """Return (manifest, directory, reused). Approved text is synthesized verbatim."""
    run, script = load_saved_script(repository, workflow_id, script_id, revision)
    approval = find_approval(data_dir, run, script)
    if approval is None:
        raise ApprovalRequiredError()
    provenance = provider.provenance()
    identity = {
        "script_sha256": approval.script_sha256, "workflow_id": str(workflow_id),
        "settings": settings.model_dump(mode="json"),
        "model": provenance.model_dump(mode="json", exclude={"device"}),
    }
    fingerprint = sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:16]
    root = narration_root(data_dir, script.project_id, script.id, script.revision)
    destination = root / fingerprint
    if destination.exists() and not force:
        return _load_existing(destination), destination, True

    temporary = None
    try:
        try:
            root.mkdir(parents=True, exist_ok=True)
            temporary = Path(mkdtemp(prefix=f".{fingerprint}-", dir=root))
            (temporary / "segments").mkdir()
        except OSError:
            raise NarrationError("The narration output directory could not be created.") from None
        rate = provenance.sample_rate
        rendered = []
        for segment in script.segments:  # Already validated as consecutive from 1.
            speech = provider.synthesize(segment.narration_text, voice=settings.voice,
                                         speed=settings.speed)
            if speech.sample_rate != rate or not speech.pcm or len(speech.pcm) % 2:
                raise NarrationProviderError()
            name = f"segments/{segment.sequence_order:02d}.wav"
            _write_wav(temporary / name, [speech.pcm], rate)
            rendered.append((segment, name, speech))
        pause = b"\x00\x00" * round(settings.pause_seconds * rate)
        frames = []
        for index, (_, _, speech) in enumerate(rendered):
            frames.extend((pause, speech.pcm) if index else (speech.pcm,))
        _write_wav(temporary / "narration.wav", frames, rate)

        cursor, segments = 0.0, []
        for index, (segment, name, speech) in enumerate(rendered):
            if index:
                cursor += len(pause) / 2 / rate
            measured = measure_duration(temporary / name, ffprobe)
            segments.append(SegmentAudio(
                segment_id=segment.id, sequence_order=segment.sequence_order,
                narration_text=segment.narration_text, word_count=len(segment.narration_text.split()),
                phonemes=speech.phonemes, estimated_duration_seconds=segment.estimated_duration_seconds,
                file=name, sha256=_file_sha256(temporary / name),
                measured_duration_seconds=round(measured, 3),
                start_seconds=round(cursor, 3), end_seconds=round(cursor + measured, 3),
            ))
            cursor += measured
        total = measure_duration(temporary / "narration.wav", ffprobe)
        if abs(total - cursor) > TIMING_TOLERANCE_SECONDS:
            raise FFprobeError("Measured segment timings do not match the assembled narration.")
        result = run.result
        manifest = NarrationManifest(
            fingerprint=fingerprint, generated_at=(now or (lambda: datetime.now(timezone.utc)))(),
            project_id=script.project_id, workflow_id=workflow_id, script_id=script.id,
            script_revision=script.revision, script_sha256=approval.script_sha256,
            script_title=script.title, approval_id=approval.approval.id,
            approved_by=approval.approval.approved_by, approved_at=approval.approval.approved_at,
            settings=settings, model=provenance, segments=tuple(segments),
            narration_sha256=_file_sha256(temporary / "narration.wav"),
            timing=timing_report(total, script.estimated_speech_duration_seconds,
                                 script.target_duration_seconds),
            workflow_is_simulated=result.is_simulated, input_is_synthetic=result.input_is_synthetic,
        )
        try:
            (temporary / "narration.json").write_text(manifest.model_dump_json(indent=2) + "\n",
                                                     encoding="utf-8")
            if destination.exists():
                # --force keeps the earlier output for comparison instead of deleting it.
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                destination.rename(root / f"{fingerprint}.superseded-{stamp}")
            temporary.rename(destination)
            temporary = None
        except OSError:
            raise NarrationError("The narration output could not be saved.") from None
    except (OSError, wave.Error):
        raise NarrationError("Narration audio could not be written. No narration was saved.") from None
    finally:
        if temporary is not None:
            shutil.rmtree(temporary, ignore_errors=True)
    return manifest, destination, False
