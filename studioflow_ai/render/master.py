"""Final audio mastering and export (Phase 4.4), local FFmpeg/FFprobe only.

Two-pass EBU R128 loudness normalization of the rendered review MP4's audio. The
video stream is copied bit-for-bit, and the input file is never modified. The
operation measures the encoded result, verifies video and audio timing, and writes
a small production manifest. Background music is disabled; `SoundtrackSpec`
reserves the shape of a future, licensed, opt-in soundtrack.
"""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import mkstemp
from typing import Any


MASTER_SCHEMA = "studioflow.master-manifest.v1"
DEFAULT_INPUT = Path("data/renderer/out/pilot-full-preview.mp4")
DEFAULT_OUTPUT = Path("data/renderer/out/pilot-mastered.mp4")
DEFAULT_RENDER_MANIFEST = Path("renderer/public/prepared/current/render-manifest.json")


class MasteringError(Exception):
    """A mastering precondition or FFmpeg/FFprobe step failed; nothing was published."""


@dataclass(frozen=True)
class SoundtrackSpec:
    """Reserved for a future optional soundtrack; it must carry its license reference."""

    path: Path
    license_reference: str
    gain_db: float = -18.0


@dataclass(frozen=True)
class MasteringSettings:
    """Channel production targets (house settings, not platform requirements)."""

    integrated_lufs: float = -16.0
    true_peak_dbtp: float = -2.0
    loudness_range_lu: float = 7.0
    # The limiter aims this far below the true-peak target so AAC encoding overshoot
    # still lands at or under the target; the encoded result is measured either way.
    true_peak_margin_db: float = 0.5
    integrated_tolerance_lu: float = 0.5
    audio_bitrate: str = "192k"
    sample_rate: int = 48000
    channels: int = 2
    soundtrack: SoundtrackSpec | None = None

    def validate(self) -> None:
        checks = [
            (-40.0 <= self.integrated_lufs <= -5.0, "integrated loudness must be between -40 and -5 LUFS"),
            (-9.0 <= self.true_peak_dbtp <= 0.0, "true peak must be between -9 and 0 dBTP"),
            (1.0 <= self.loudness_range_lu <= 20.0, "loudness range must be between 1 and 20 LU"),
            (0.0 <= self.true_peak_margin_db <= 3.0, "true-peak margin must be between 0 and 3 dB"),
            (0.0 < self.integrated_tolerance_lu <= 2.0, "loudness tolerance must be between 0 and 2 LU"),
            (re.fullmatch(r"\d{2,3}k", self.audio_bitrate) is not None, "audio bitrate must look like 192k"),
            (self.sample_rate == 48000 and self.channels == 2, "output audio must be 48 kHz stereo"),
        ]
        for ok, message in checks:
            if not ok:
                raise MasteringError(message)
        if self.soundtrack is not None:
            raise MasteringError("Background music is disabled: soundtrack mixing is not implemented yet.")

    @property
    def limiter_true_peak(self) -> float:
        return round(self.true_peak_dbtp - self.true_peak_margin_db, 2)


# ------------------------------------------------------------------ helpers

def file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        completed = subprocess.run(command, capture_output=True, text=True, check=False, timeout=1800)
    except (OSError, subprocess.SubprocessError) as exc:
        raise MasteringError(f"{command[0]} could not run: {type(exc).__name__}") from None
    if completed.returncode != 0:
        tail = completed.stderr.strip().splitlines()[-1:] or ["(no output)"]
        raise MasteringError(f"{command[0]} failed: {tail[0]}")
    return completed


def parse_loudnorm(stderr: str) -> dict[str, Any]:
    """The last JSON object loudnorm printed to stderr, numbers converted to float."""
    blocks = re.findall(r"\{[^{}]*\}", stderr)
    if not blocks:
        raise MasteringError("loudnorm did not report measurements")
    raw = json.loads(blocks[-1])
    parsed: dict[str, Any] = {}
    for key, value in raw.items():
        try:
            parsed[key] = float(value)
        except (TypeError, ValueError):
            parsed[key] = value
    return parsed


def measure_loudness(path: Path, settings: MasteringSettings, ffmpeg: str = "ffmpeg") -> dict[str, Any]:
    """Pass-1 style EBU R128 analysis of the first audio stream (integrated, true peak, LRA)."""
    target = f"I={settings.integrated_lufs}:TP={settings.limiter_true_peak}:LRA={settings.loudness_range_lu}"
    completed = _run([ffmpeg, "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0",
                      "-af", f"loudnorm={target}:print_format=json", "-f", "null", "-"])
    m = parse_loudnorm(completed.stderr)
    return {"integrated_lufs": m["input_i"], "true_peak_dbtp": m["input_tp"], "loudness_range_lu": m["input_lra"],
            "threshold_lufs": m["input_thresh"], "target_offset_lu": m["target_offset"]}


def probe(path: Path, ffprobe: str = "ffprobe") -> dict[str, Any]:
    completed = _run([ffprobe, "-v", "error", "-count_frames", "-show_entries",
                      "stream=index,codec_type,codec_name,width,height,r_frame_rate,nb_read_frames,nb_frames,"
                      "duration,start_time,sample_rate,channels:format=duration",
                      "-of", "json", str(path)])
    data = json.loads(completed.stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None or audio is None:
        raise MasteringError("The file must contain one video and one audio stream.")
    num, den = (int(x) for x in video["r_frame_rate"].split("/"))
    return {
        "video": {"codec": video["codec_name"], "width": int(video["width"]), "height": int(video["height"]),
                  "fps": num / den, "frames": int(video.get("nb_read_frames") or video["nb_frames"]),
                  "duration_seconds": float(video["duration"]), "start_seconds": float(video.get("start_time", 0))},
        "audio": {"codec": audio["codec_name"], "sample_rate": int(audio["sample_rate"]),
                  "channels": int(audio["channels"]), "duration_seconds": float(audio["duration"]),
                  "start_seconds": float(audio.get("start_time", 0))},
        "container_duration_seconds": float(data["format"]["duration"]),
    }


def video_stream_md5(path: Path, ffmpeg: str = "ffmpeg") -> str:
    """MD5 of the copied video bitstream (equal hashes = identical encoded frames)."""
    completed = _run([ffmpeg, "-v", "error", "-i", str(path), "-map", "0:v:0", "-c", "copy", "-f", "md5", "-"])
    return completed.stdout.strip().removeprefix("MD5=")


def loudnorm_second_pass(measured: dict[str, Any], settings: MasteringSettings) -> str:
    """Audio filter for the second pass: measured values in, resampled to the output rate."""
    return (f"loudnorm=I={settings.integrated_lufs}:TP={settings.limiter_true_peak}:LRA={settings.loudness_range_lu}"
            f":measured_I={measured['integrated_lufs']}:measured_TP={measured['true_peak_dbtp']}"
            f":measured_LRA={measured['loudness_range_lu']}:measured_thresh={measured['threshold_lufs']}"
            f":offset={measured['target_offset_lu']}:linear=true:print_format=json,aresample={settings.sample_rate}")


def _display(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


def _load_render_manifest(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not all(isinstance(data.get(key), dict) for key in ("identity", "video", "audio", "provenance")):
            raise ValueError("incomplete render manifest")
        return data
    except (OSError, ValueError, AttributeError):
        raise MasteringError("The render manifest is missing or invalid; run asset preparation first.") from None


# ------------------------------------------------------------------ operation

def master_video(
    input_path: Path = DEFAULT_INPUT, output_path: Path = DEFAULT_OUTPUT,
    render_manifest_path: Path = DEFAULT_RENDER_MANIFEST, settings: MasteringSettings | None = None,
    *, force: bool = False, ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe",
) -> dict[str, Any]:
    """Master `input_path` into `output_path` and write `<output>.json`; return that manifest."""
    settings = settings or MasteringSettings()
    settings.validate()
    if not input_path.is_file():
        raise MasteringError("The input video does not exist.")
    if input_path.resolve() == output_path.resolve():
        raise MasteringError("The output must be a new file; the review MP4 is never overwritten.")
    manifest_path = output_path.with_suffix(".json")
    if not force and (output_path.exists() or manifest_path.exists()):
        raise MasteringError("The mastered output already exists; pass --force to replace it.")
    render = _load_render_manifest(render_manifest_path)

    input_sha = file_sha256(input_path)
    before_probe = probe(input_path, ffprobe)
    before = measure_loudness(input_path, settings, ffmpeg)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = mkstemp(prefix=".mastering-", suffix=".mp4", dir=output_path.parent)
    os.close(handle)
    temp = Path(temp_name)
    try:
        second = _run([
            ffmpeg, "-hide_banner", "-nostats", "-y", "-i", str(input_path),
            "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
            "-af", loudnorm_second_pass(before, settings),
            "-c:a", "aac", "-b:a", settings.audio_bitrate, "-ar", str(settings.sample_rate),
            "-ac", str(settings.channels), "-movflags", "+faststart", str(temp),
        ])
        normalization = parse_loudnorm(second.stderr).get("normalization_type", "unknown")
        after_probe = probe(temp, ffprobe)
        after = measure_loudness(temp, settings, ffmpeg)
        same_video = video_stream_md5(input_path, ffmpeg) == video_stream_md5(temp, ffmpeg)
        temp.replace(output_path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise

    narration_seconds = float(render["video"]["narration_duration_seconds"])
    v0, v1 = before_probe["video"], after_probe["video"]
    a1 = after_probe["audio"]
    checks = {
        "video_bitstream_identical": same_video,
        "video_codec_h264": v1["codec"] == "h264",
        "resolution_1080x1920": (v1["width"], v1["height"]) == (1080, 1920),
        "frame_rate_30": abs(v1["fps"] - 30.0) < 1e-9,
        "frame_count_unchanged": v1["frames"] == v0["frames"],
        "frame_count_matches_render_manifest": v1["frames"] == int(render["video"]["duration_in_frames"]),
        "video_duration_unchanged": abs(v1["duration_seconds"] - v0["duration_seconds"]) < 1e-6,
        "audio_codec_aac": a1["codec"] == "aac",
        "audio_48khz_stereo": (a1["sample_rate"], a1["channels"]) == (settings.sample_rate, settings.channels),
        "streams_start_together": abs(a1["start_seconds"] - v1["start_seconds"]) <= 0.001,
        "audio_covers_narration": a1["duration_seconds"] >= narration_seconds - 0.01,
        "audio_ends_with_video": abs(a1["duration_seconds"] - v1["duration_seconds"]) <= 0.1,
        "integrated_loudness_on_target":
            abs(after["integrated_lufs"] - settings.integrated_lufs) <= settings.integrated_tolerance_lu,
        "true_peak_within_target": after["true_peak_dbtp"] <= settings.true_peak_dbtp,
        "input_unchanged": file_sha256(input_path) == input_sha,
    }
    verified = all(checks.values())
    identity = render["identity"]
    provenance = render["provenance"]
    manifest = {
        "schema": MASTER_SCHEMA,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "verified_pending_owner_review" if verified else "verification_failed",
        "input": {"path": _display(input_path), "sha256": input_sha, "bytes": input_path.stat().st_size},
        "output": {"path": _display(output_path), "sha256": file_sha256(output_path), "bytes": output_path.stat().st_size},
        "render_manifest": {"path": _display(render_manifest_path), "sha256": file_sha256(render_manifest_path)},
        "identity": {key: identity.get(key) for key in (
            "project_id", "workflow_id", "script_id", "script_revision", "script_sha256", "narration_fingerprint",
            "narration_sha256", "storyboard_id", "storyboard_execution_id", "caption_fingerprint")},
        "settings": {**{k: v for k, v in asdict(settings).items() if k != "soundtrack"},
                     "limiter_true_peak_dbtp": settings.limiter_true_peak, "method": "ffmpeg loudnorm, two-pass",
                     "video": "stream copy (no re-encode)"},
        "background_music": {"enabled": False, "soundtrack": None},
        "loudness": {"before": before, "after": after, "normalization_type": normalization},
        "probe": {"before": before_probe, "after": after_probe},
        "verification": {"passed": verified, "checks": checks},
        "ai_disclosure": {
            "synthetic_narration": True, "voice": render["audio"].get("voice"), "model": render["audio"].get("model"),
            "notice": provenance.get("narration_notice"), "requires_platform_ai_label_review": True,
        },
        "review": {"storyboard": provenance.get("storyboard_review_status"),
                   "captions": provenance.get("captions_review_status")},
        "publication": {"status": "not_authorized", "authorized_by": None,
                        "pending": ["final owner review of the mastered video", "publication approval"]},
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest
