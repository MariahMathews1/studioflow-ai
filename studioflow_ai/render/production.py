"""Generic production render preparation (Phase 5.5B), read-only on every original.

Binds ONE validated visual composition (a scene assembly or a single generation)
to the exact storyboard, narration and caption artifacts it was made from, and
writes a production render manifest plus a hash-checked narration copy into an
isolated folder: renderer/public/prepared/productions/<project_id>/<production_id>/.
The pilot's prepared/current folder is never written. Timing comes only from the
storyboard (which already follows the measured narration); nothing is retimed.
"""

from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from tempfile import mkdtemp
from uuid import UUID

from studioflow_ai.storyboard.service import StoryboardInputs
from studioflow_ai.visual.agent import VisualCompositionRequest
from studioflow_ai.visual.review_edit import REVISIONS, ReviewEditError, verify_revision, visual_approval
from studioflow_ai.visual.scene_store import SceneStore
from studioflow_ai.visual.service import CompositionStorageError, load_result
from studioflow_ai.visual.validation import outline_from_storyboard, validate_composition
from .prepare import RenderPreparationError, _sha, build_manifest, load_captions, load_storyboard, verify_identity


PRODUCTION_SCHEMA = "studioflow.production-render-manifest.v1"
PUBLIC_DIR = Path("renderer/public")
PRODUCTIONS = "prepared/productions"
PILOT_PREFIX = "prepared/current"


def _canonical(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def load_visual(result_file: Path) -> dict:
    """Load a saved visual result with its full integrity checks.

    Scene assemblies must be the CURRENT selection of their operation (stale
    assemblies, failed/interrupted scenes and tampered attempts/repairs are
    refused by the scene store) and their exported renderer files must equal the
    validated result.
    """
    result_file = Path(result_file).resolve()
    try:
        result = load_result(result_file)
        request = VisualCompositionRequest.model_validate_json((result_file.parent / "request.json").read_text("utf-8"))
    except (CompositionStorageError, OSError, ValueError):
        raise RenderPreparationError("The visual composition result is missing, incomplete or modified.") from None
    execution_dir = result_file.parent
    kind, production_id, selection = "single_generation", result.execution_id, None
    if execution_dir.parent.parent.name == "assemblies":
        operation = execution_dir.parent.parent.parent
        try:
            production_id = UUID(execution_dir.parent.name)
            info = SceneStore(operation).inspect()
            selection = json.loads((execution_dir / "selection.json").read_text("utf-8"))["attempt_ids"]
        except (CompositionStorageError, OSError, ValueError, KeyError, TypeError):
            raise RenderPreparationError("The scene assembly or its operation history failed integrity checks.") from None
        if str(result_file) not in info["current_assemblies"] or info["status"] != "awaiting_human_review":
            raise RenderPreparationError("The assembly is stale or its scene operation is incomplete.")
        kind = "scene_assembly"
    revision = None
    if execution_dir.parent.parent.name == REVISIONS:
        # A versioned review revision: re-derived from its verified base chain and edits.
        try:
            record, base = verify_revision(result_file)
            approval = visual_approval(execution_dir.parent, record)
        except (ReviewEditError, CompositionStorageError):
            raise RenderPreparationError("The review revision or its base chain failed integrity checks.") from None
        kind, production_id, selection = "review_revision", record.revision_id, base["selection"]
        revision = {"revision_id": str(record.revision_id), "sequence": record.sequence,
                    "revision_chain": [*base["chain"], str(record.revision_id)], "base_kind": record.base_kind,
                    "base_result_sha256": record.base_result_sha256, "assembly_result_sha256": _sha(base["assembly"]),
                    "edited_scene_ids": [s.scene_id for s in record.scenes],
                    "human_visual_review": "approved" if approval else "pending", "publication_status": "not_authorized"}
    composition = result.composition.model_dump(mode="json")
    outline = result.outline.model_dump(mode="json")
    try:
        exported = json.loads((execution_dir / "renderer-input.json").read_text("utf-8"))
        files_match = (exported.get("composition") == composition and exported.get("outline") == outline
                       and json.loads((execution_dir / "composition.json").read_text("utf-8")) == composition
                       and json.loads((execution_dir / "outline.json").read_text("utf-8")) == outline)
    except (OSError, ValueError, AttributeError):
        files_match = False
    if not files_match or result.validation_status != "passed" or not validate_composition(composition, outline).ok:
        raise RenderPreparationError("The exported composition differs from its validated result.")
    return {"result": result, "request": request, "kind": kind, "production_id": production_id,
            "selection": selection, "revision": revision, "result_sha256": _sha(result_file), "composition": composition, "outline": outline}


def verify_visual(inputs: StoryboardInputs, storyboard, visual: dict) -> None:
    """The composition was made from exactly this storyboard, script and narration."""
    result, request, manifest = visual["result"], visual["request"], inputs.manifest
    board = storyboard.storyboard
    if (result.project_id, result.workflow_id, result.script_revision, result.storyboard_execution_id) != (
            manifest.project_id, manifest.workflow_id, manifest.script_revision, storyboard.execution_id):
        raise RenderPreparationError("The composition belongs to a different project, workflow, revision or storyboard.")
    if request.storyboard != storyboard or result.outline != outline_from_storyboard(board):
        raise RenderPreparationError("The composition was generated from a different or modified storyboard.")
    identity = result.composition.identity
    if (identity.storyboard_id, identity.script_id, identity.script_sha256, identity.narration_fingerprint,
            identity.narration_sha256) != (board.id, manifest.script_id, manifest.script_sha256, manifest.fingerprint,
                                           manifest.narration_sha256):
        raise RenderPreparationError("The composition identity does not match the script and narration.")
    verify_timing(board, visual["outline"])


def verify_timing(board, outline: dict) -> None:
    """The renderer derives frames from outline beat durations; they must reproduce the
    storyboard's absolute frames exactly (the single timing authority)."""
    cursor = 0
    if [s["scene_id"] for s in outline["scenes"]] != [s.scene_id for s in board.scenes]:
        raise RenderPreparationError("Composition scenes do not follow the storyboard.")
    for scene, planned in zip(board.scenes, outline["scenes"]):
        if scene.start_frame != cursor or [b["beat_id"] for b in planned["beats"]] != [b.beat_id for b in scene.beats]:
            raise RenderPreparationError("Composition timing does not match the storyboard.")
        for beat, outlined in zip(scene.beats, planned["beats"]):
            if beat.start_frame != cursor or outlined["duration_frames"] != beat.end_frame - beat.start_frame:
                raise RenderPreparationError("Composition beat timing does not match the storyboard.")
            cursor = beat.end_frame
        if cursor != scene.end_frame:
            raise RenderPreparationError("Composition timing does not match the storyboard.")
    if cursor != board.total_frames:
        raise RenderPreparationError("Composition timing does not cover the narration.")


def production_directory(public_dir: Path, project_id: UUID, production_id: UUID) -> tuple[Path, str]:
    prefix = f"{PRODUCTIONS}/{project_id}/{production_id}"
    return Path(public_dir) / prefix, prefix


def prepare_production(data_dir: Path, inputs: StoryboardInputs, *, visual_result: Path, storyboard_execution_id: UUID,
                       caption_fingerprint: str, public_dir: Path = PUBLIC_DIR) -> dict:
    visual = load_visual(visual_result)
    storyboard = load_storyboard(data_dir, inputs, storyboard_execution_id)
    captions = load_captions(data_dir, inputs, caption_fingerprint)
    verify_identity(inputs, storyboard, captions)
    verify_visual(inputs, storyboard, visual)
    result = visual["result"]
    output, prefix = production_directory(public_dir, inputs.manifest.project_id, visual["production_id"])
    if prefix.startswith(PILOT_PREFIX) or output.resolve().is_relative_to((Path(public_dir) / PILOT_PREFIX).resolve()):
        raise RenderPreparationError("Production assets may never be written to the pilot folder.")
    payload = build_manifest(inputs, storyboard, captions, caption_fingerprint=caption_fingerprint)
    payload["schema"] = PRODUCTION_SCHEMA
    payload["audio"]["file"] = f"{prefix}/narration.wav"
    payload["provenance"]["composition_is_synthetic"] = result.composition.is_synthetic_test_data
    payload["production"] = {
        "production_id": str(visual["production_id"]), "kind": visual["kind"], "static_prefix": prefix,
        "visual_execution_id": str(result.execution_id), "visual_result_sha256": visual["result_sha256"],
        "composition_sha256": _canonical(visual["composition"]), "outline_sha256": _canonical(visual["outline"]),
        "selected_attempt_ids": visual["selection"], "approval_id": str(result.approval_id),
        "creative_warning_count": len(result.creative_warnings), "visual_fact_check_status": result.visual_fact_check_status,
        "human_review_status": result.human_review_status, "review_preview_only": True,
    }
    if visual["revision"] is not None:
        payload["production"]["review_revision"] = visual["revision"]
    payload["visual"] = {"composition": visual["composition"], "outline": visual["outline"]}
    source_audio = inputs.narration_directory / inputs.manifest.narration_file
    temporary = None
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = Path(mkdtemp(prefix=".prepare-", dir=output.parent))
        shutil.copyfile(source_audio, temporary / "narration.wav")
        if _sha(temporary / "narration.wav") != inputs.manifest.narration_sha256:
            raise RenderPreparationError("The narration copy does not match its recorded hash.")
        (temporary / "production-manifest.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        # Derived copy for THIS production only; other projects/productions and the pilot are untouched.
        if output.exists():
            shutil.rmtree(output)
        temporary.rename(output)
        temporary = None
    except OSError:
        raise RenderPreparationError("Production assets could not be written.") from None
    finally:
        if temporary is not None:
            shutil.rmtree(temporary, ignore_errors=True)
    return {
        "prepared_directory": str(output.resolve()), "manifest_static_path": f"{prefix}/production-manifest.json",
        "manifest_file": str((output / "production-manifest.json").resolve()),
        "identity": payload["identity"], "production": payload["production"], "video": payload["video"],
        "scenes": len(payload["scenes"]), "beats": sum(len(s["beats"]) for s in payload["scenes"]),
        "captions": len(payload["captions"]["items"]), "caption_sync_status": captions.sync_status,
        "composition_is_synthetic": result.composition.is_synthetic_test_data, "originals_modified": False,
        "publication_status": "not_authorized",
    }


def verify_review_video(video: Path, manifest_file: Path, ffprobe: str = "ffprobe") -> dict:
    """FFprobe checks of a rendered production review against its manifest: decoded
    frame count, size/rate, H.264 + AAC stereo and stream timing. Raises on mismatch."""
    from .master import MasteringError, probe
    manifest = json.loads(Path(manifest_file).read_text("utf-8"))
    if manifest.get("schema") != PRODUCTION_SCHEMA:
        raise RenderPreparationError("Not a production render manifest.")
    try:
        info = probe(Path(video), ffprobe)
    except (MasteringError, OSError, ValueError, KeyError):
        raise RenderPreparationError("The review video could not be probed.") from None
    v, a, spec = info["video"], info["audio"], manifest["video"]
    frames, fps = spec["duration_in_frames"], spec["fps"]
    checks = {
        "h264_video": v["codec"] == "h264",
        "resolution_1080x1920": (v["width"], v["height"]) == (spec["width"], spec["height"]),
        "fps_30": abs(v["fps"] - fps) < 1e-9,
        "decoded_frames_match_timeline": v["frames"] == frames,
        "video_duration_matches_frames": abs(v["duration_seconds"] - frames / fps) <= 1 / fps,
        "aac_stereo_audio": a["codec"] == "aac" and a["channels"] == 2,
        "audio_covers_narration": a["duration_seconds"] >= spec["narration_duration_seconds"] - 0.05,
        "audio_ends_with_video": abs(a["duration_seconds"] - v["duration_seconds"]) <= 0.1,
        "streams_start_at_zero": abs(v["start_seconds"]) < 1e-3 and abs(a["start_seconds"]) < 1e-3,
    }
    # A stream that merely exists is not enough: it must carry this production's narration.
    narration = Path(manifest_file).parent / "narration.wav"
    if not narration.is_file() or _sha(narration) != manifest["audio"]["sha256"]:
        raise RenderPreparationError("The prepared narration copy is missing or modified.")
    content = audio_content_report(Path(video), narration, captions=manifest["captions"]["items"])
    checks.update(content["checks"])
    report = {"video_file": str(Path(video).resolve()), "probe": info, "audio_content": content["measures"],
              "checks": checks, "passed": all(checks.values()),
              "production_id": manifest["production"]["production_id"], "publication_status": "not_authorized"}
    if not report["passed"]:
        raise RenderPreparationError("Review video failed verification: " + ", ".join(k for k, ok in checks.items() if not ok))
    return report


# ------------------------------------------------- narration content (Phase 5.5B fix)

AUDIO_RATE = 8000          # analysis rate: speech envelope and waveform, not fidelity
WINDOW = AUDIO_RATE // 100  # 10 ms envelope windows
ACTIVE_DBFS = -45.0
MAX_LAG_WINDOWS = 20        # search +/-200 ms for the best alignment


def _decode_mono(path: Path, ffmpeg: str = "ffmpeg"):
    """First audio stream as mono 16-bit PCM at AUDIO_RATE (stereo is averaged)."""
    import array
    import subprocess
    completed = subprocess.run([ffmpeg, "-v", "error", "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar",
                                str(AUDIO_RATE), "-f", "s16le", "-acodec", "pcm_s16le", "-"], capture_output=True)
    if completed.returncode != 0 or not completed.stdout:
        raise RenderPreparationError("Audio could not be decoded for content verification.")
    samples = array.array("h")
    samples.frombytes(completed.stdout[: len(completed.stdout) // 2 * 2])
    if sys.byteorder != "little":
        samples.byteswap()
    return samples


def _dbfs(value: float) -> float:
    import math
    return 20 * math.log10(value / 32768) if value > 0 else -120.0


def _envelope(samples) -> list[float]:
    import math
    return [math.sqrt(sum(s * s for s in samples[i:i + WINDOW]) / WINDOW) for i in range(0, len(samples) - WINDOW + 1, WINDOW)]


def _pearson(a, b) -> float:
    import math
    n = min(len(a), len(b))
    if n < 2:
        return 0.0
    ma, mb = sum(a[:n]) / n, sum(b[:n]) / n
    num = sum((a[i] - ma) * (b[i] - mb) for i in range(n))
    den = math.sqrt(sum((a[i] - ma) ** 2 for i in range(n)) * sum((b[i] - mb) ** 2 for i in range(n)))
    return num / den if den else 0.0


def audio_content_report(video: Path, narration: Path, ffmpeg: str = "ffmpeg", captions=()) -> dict:
    """Does the rendered audio actually contain THIS narration, audibly, completely and in sync?

    A present-but-silent, wrong, truncated or shifted stream fails even though
    FFprobe reports a valid AAC track. Pure standard library (no numpy).
    """
    import math
    reference, rendered = _decode_mono(narration, ffmpeg), _decode_mono(video, ffmpeg)
    env_ref, env_out = _envelope(reference), _envelope(rendered)
    best = max(((_pearson(env_ref[max(0, -lag):], env_out[max(0, lag):]), lag)
                for lag in range(-MAX_LAG_WINDOWS, MAX_LAG_WINDOWS + 1)), key=lambda item: item[0])
    lag = best[1] * WINDOW
    a, b = reference[max(0, -lag):], rendered[max(0, lag):]
    n = min(len(a), len(b))
    dot = sum(a[i] * b[i] for i in range(n))
    waveform = dot / math.sqrt(sum(x * x for x in a[:n]) * sum(y * y for y in b[:n]) or 1)
    rms = lambda s: math.sqrt(sum(x * x for x in s) / len(s)) if len(s) else 0.0  # noqa: E731
    active = [i for i, v in enumerate(env_ref) if _dbfs(v) > ACTIVE_DBFS]
    shift = best[1]
    covered = sum(1 for i in active if 0 <= i + shift < len(env_out) and _dbfs(env_out[i + shift]) > ACTIVE_DBFS - 10)
    measures = {
        "narration_rms_dbfs": round(_dbfs(rms(reference)), 2), "rendered_rms_dbfs": round(_dbfs(rms(rendered)), 2),
        "narration_peak_dbfs": round(_dbfs(max(map(abs, reference), default=0)), 2),
        "rendered_peak_dbfs": round(_dbfs(max(map(abs, rendered), default=0)), 2),
        "narration_seconds": round(len(reference) / AUDIO_RATE, 3), "rendered_seconds": round(len(rendered) / AUDIO_RATE, 3),
        "envelope_correlation": round(best[0], 4), "waveform_correlation": round(waveform, 4),
        "offset_ms": round(1000 * lag / AUDIO_RATE, 1), "speech_coverage": round(covered / len(active), 4) if active else 0.0,
    }
    checks = {
        "narration_audible": measures["rendered_rms_dbfs"] > -50 and measures["rendered_peak_dbfs"] > -30,
        "narration_level_preserved": abs(measures["rendered_rms_dbfs"] - measures["narration_rms_dbfs"]) <= 3,
        "narration_content_matches": measures["envelope_correlation"] >= 0.9 and measures["waveform_correlation"] >= 0.8,
        "narration_synchronized": abs(measures["offset_ms"]) <= 1000 / 30,
        "narration_complete": measures["speech_coverage"] >= 0.98
                              and measures["rendered_seconds"] >= measures["narration_seconds"] - 0.05,
    }
    if captions:
        # Every caption must be on screen while its words are audibly spoken in the render.
        silent = [c["caption_id"] for c in captions
                  if not any(_dbfs(v) > ACTIVE_DBFS for v in env_out[int(c["start_seconds"] * 100):max(int(c["end_seconds"] * 100),
                                                                                                         int(c["start_seconds"] * 100) + 1)])]
        measures["captions_without_speech"] = silent
        checks["captions_synchronized_with_speech"] = not silent
    return {"measures": measures, "checks": checks}


def ide_review_copy(video: Path, output: Path, manifest_file: Path, ffmpeg: str = "ffmpeg") -> dict:
    """A playback copy for editors whose embedded player lacks an AAC decoder
    (e.g. VS Code's bundled FFmpeg: H.264/MP3/Vorbis, no AAC), which shows the
    picture but plays silence. The H.264 stream is copied bit-for-bit; only the
    audio is transcoded to MP3. Never overwrites; the AAC review stays the
    authoritative input for mastering. The copy is content-verified too."""
    import subprocess
    from .master import probe, video_stream_md5
    video, output = Path(video), Path(output)
    if output.exists() or output.resolve() == video.resolve():
        raise RenderPreparationError("The review copy must be a new file; nothing was overwritten.")
    source = verify_review_video(video, manifest_file)
    output.parent.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run([ffmpeg, "-v", "error", "-n", "-i", str(video), "-map", "0:v:0", "-map", "0:a:0",
                                "-c:v", "copy", "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                                "-movflags", "+faststart", str(output)], capture_output=True, text=True)
    if completed.returncode != 0:
        output.unlink(missing_ok=True)
        raise RenderPreparationError("The review copy could not be encoded.")
    info = probe(output)
    narration = Path(manifest_file).parent / "narration.wav"
    content = audio_content_report(output, narration, ffmpeg, captions=json.loads(Path(manifest_file).read_text("utf-8"))["captions"]["items"])
    checks = {"video_bitstream_identical": video_stream_md5(output) == video_stream_md5(video),
              "mp3_stereo_audio": info["audio"]["codec"] == "mp3" and info["audio"]["channels"] == 2,
              "decoded_frames_match": info["video"]["frames"] == source["probe"]["video"]["frames"], **content["checks"]}
    report = {"source_video": str(video.resolve()), "review_copy": str(output.resolve()), "probe": info,
              "audio_content": content["measures"], "checks": checks, "passed": all(checks.values()),
              "purpose": "IDE playback only; master from the AAC review.", "publication_status": "not_authorized"}
    if not report["passed"]:
        output.unlink(missing_ok=True)  # never leave an unverified copy that looks usable
        raise RenderPreparationError("Review copy failed verification: " + ", ".join(k for k, ok in checks.items() if not ok))
    return report


def review_window(manifest_file: Path, scene_ids=(), beat_ids=(), frames: tuple[int, int] | None = None) -> dict:
    """Frame window(s) for reviewing selected scenes/beats (or an explicit range) of a
    prepared production, derived from the manifest outline (the storyboard timing).
    Returns the inclusive render range, representative frames per beat and the exact
    Remotion commands; it renders nothing itself."""
    manifest_file = Path(manifest_file)
    manifest = json.loads(manifest_file.read_text("utf-8"))
    total, cursor, beats = manifest["video"]["duration_in_frames"], 0, []
    for scene in manifest["visual"]["outline"]["scenes"]:
        for beat in scene["beats"]:
            beats.append({"scene_id": scene["scene_id"], "beat_id": beat["beat_id"],
                          "start_frame": cursor, "end_frame": cursor + beat["duration_frames"]})
            cursor += beat["duration_frames"]
    wanted = [b for b in beats if b["scene_id"] in set(scene_ids) or b["beat_id"] in set(beat_ids)]
    if frames is not None:
        first, last = frames
        if not 0 <= first <= last < total:
            raise RenderPreparationError(f"Frames must lie within 0–{total - 1}.")
        wanted = [b for b in beats if b["start_frame"] <= last and b["end_frame"] > first]
    elif not wanted or len(wanted) != len({b["beat_id"] for b in wanted}) or (
            set(scene_ids) - {b["scene_id"] for b in beats}) or (set(beat_ids) - {b["beat_id"] for b in beats}):
        raise RenderPreparationError("Name existing scene or beat IDs, or an explicit frame range.")
    else:
        first, last = min(b["start_frame"] for b in wanted), max(b["end_frame"] for b in wanted) - 1
    for beat in wanted:  # early, middle and late in every beat, clamped to the requested range
        a, b = max(beat["start_frame"], first), min(beat["end_frame"] - 1, last)
        beat["representative_frames"] = sorted({min(b, a + 6), (a + b) // 2, max(a, b - 4)})
    props = json.dumps({"manifestPath": manifest["production"]["static_prefix"] + "/production-manifest.json"})
    return {"start_frame": first, "end_frame": last, "frame_count": last - first + 1, "beats": wanted,
            "render_command": ["npx", "remotion", "render", "src/index.ts", "Production", "<output.mp4>",
                               f"--frames={first}-{last}", "--codec=h264", "--audio-codec=aac", f"--props={props}"],
            "still_command": ["npx", "remotion", "still", "src/index.ts", "Production", "<output.png>",
                              "--frame=<N>", f"--props={props}"],
            "working_directory": "renderer", "publication_status": "not_authorized"}


def render_review_range(window: dict, output: Path, renderer_dir: Path = Path("renderer")) -> dict:
    """Renders only the window's frames to a NEW file (never overwrites). Review only."""
    import subprocess
    output = Path(output).resolve()
    if output.exists():
        raise RenderPreparationError("The review range output already exists; nothing was overwritten.")
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [str(output) if part == "<output.mp4>" else part for part in window["render_command"]]
    completed = subprocess.run(command, cwd=renderer_dir, capture_output=True, text=True)
    if completed.returncode != 0 or not output.exists():
        raise RenderPreparationError("The review range could not be rendered.")
    return {"output": str(output), "start_frame": window["start_frame"], "end_frame": window["end_frame"],
            "publication_status": "not_authorized"}
