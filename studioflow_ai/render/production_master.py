"""Generic production mastering (Phase 5.5D), local FFmpeg/FFprobe only.

Masters the review MP4 of ONE prepared production (scene assembly or review
revision). Before any mastering it checks that:

- the visual result is intact and is the composition the manifest was prepared
  from (and, for a review revision, its chain and live visual approval);
- the review MP4 passes every production check, including audio content against
  the hash-checked narration;
- optionally, rendered stills of the manifest match the MP4's decoded frames.

It then reuses the Phase 4.4 two-pass `master_video` unchanged: video stream
copy, LogicFrame targets of −16 LUFS, ≤ −2 dBTP and a 7 LU range. The master is
re-verified with an independent EBU R128 measurement, the loudness range and an
audio-content comparison against the narration.

Nothing is overwritten. Mastering completion never authorises publication.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from .master import MasteringError, MasteringSettings, file_sha256, master_video
from .prepare import RenderPreparationError
from .production import _canonical, audio_content_report, load_visual, review_window, verify_review_video

EXPORTS = Path("data/publication")
MASTER_NAME = "final-master.mp4"
REPORT_SCHEMA = "studioflow.production-mastering.v1"
SPOT_CHECK_MIN_PSNR_DB = 30.0


def export_directory(manifest: dict, root: Path = EXPORTS) -> Path:
    return Path(root) / manifest["identity"]["project_id"] / manifest["production"]["production_id"]


def ebur128(path: Path, ffmpeg: str = "ffmpeg") -> dict:
    """Independent EBU R128 summary (ffmpeg ebur128 filter, true-peak mode)."""
    completed = subprocess.run([ffmpeg, "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0",
                                "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    summary = completed.stderr[completed.stderr.rfind("Summary:"):]
    values = {key: re.search(pattern, summary) for key, pattern in (
        ("integrated_lufs", r"I:\s+(-?[\d.]+) LUFS"), ("loudness_range_lu", r"LRA:\s+(-?[\d.]+) LU"),
        ("true_peak_dbtp", r"Peak:\s+(-?[\d.]+) dBFS"))}
    if completed.returncode != 0 or not all(values.values()):
        raise MasteringError("ebur128 did not report a summary")
    return {key: float(match.group(1)) for key, match in values.items()}


def visual_spot_check(video: Path, manifest_file: Path, frames: list[int], *, renderer_dir: Path = Path("renderer"),
                      ffmpeg: str = "ffmpeg") -> dict:
    """Render stills of the manifest with Remotion and compare them with the MP4's decoded frames (PSNR).
    A review MP4 rendered from a different composition or manifest fails."""
    window = review_window(manifest_file, frames=(0, json.loads(Path(manifest_file).read_text())["video"]["duration_in_frames"] - 1))
    rows = []
    with TemporaryDirectory() as tmp:
        for frame in frames:
            still, decoded = Path(tmp) / f"still-{frame}.png", Path(tmp) / f"mp4-{frame}.png"
            command = [str(still) if p == "<output.png>" else f"--frame={frame}" if p == "--frame=<N>" else p
                       for p in window["still_command"]]
            rendered = subprocess.run(command, cwd=renderer_dir, capture_output=True, text=True)
            extracted = subprocess.run([ffmpeg, "-v", "error", "-i", str(video), "-vf", f"select=eq(n\\,{frame})",
                                        "-frames:v", "1", "-fps_mode", "passthrough", str(decoded)], capture_output=True, text=True)
            psnr = None
            if rendered.returncode == 0 and extracted.returncode == 0 and still.exists() and decoded.exists():
                compared = subprocess.run([ffmpeg, "-v", "info", "-i", str(decoded), "-i", str(still), "-lavfi",
                                           "[0][1]scale2ref[a][b];[a][b]psnr", "-f", "null", "-"], capture_output=True, text=True)
                match = re.search(r"average:([\d.]+|inf)", compared.stderr)
                psnr = None if match is None else float("inf") if match.group(1) == "inf" else float(match.group(1))
            rows.append({"frame": frame, "psnr_db": psnr, "passed": psnr is not None and psnr >= SPOT_CHECK_MIN_PSNR_DB})
    return {"method": "Remotion still vs decoded MP4 frame, PSNR", "minimum_psnr_db": SPOT_CHECK_MIN_PSNR_DB,
            "frames": rows, "passed": bool(rows) and all(r["passed"] for r in rows)}


def default_spot_frames(manifest_file: Path) -> list[int]:
    """One frame in the middle of every scene (storyboard timing)."""
    manifest = json.loads(Path(manifest_file).read_text("utf-8"))
    return [(s["start_frame"] + s["end_frame"]) // 2 for s in manifest["scenes"]]


def preflight(review_video: Path, manifest_file: Path, visual_result: Path, *, require_visual_approval: bool = True) -> dict:
    """Everything that must hold BEFORE mastering. Raises on the first failure; writes nothing."""
    manifest_file = Path(manifest_file)
    manifest = json.loads(manifest_file.read_text("utf-8"))
    production = manifest["production"]
    visual = load_visual(visual_result)  # full integrity (assembly currency / revision re-derivation)
    revision = visual["revision"]
    binding = {
        "visual_result_matches_manifest": file_sha256(Path(visual_result)) == production["visual_result_sha256"],
        "composition_matches_manifest": (_canonical(visual["composition"]) == production["composition_sha256"]
                                         and manifest["visual"]["composition"] == visual["composition"]),
        "outline_matches_manifest": _canonical(visual["outline"]) == production["outline_sha256"],
        "production_id_matches": str(visual["production_id"]) == production["production_id"],
        "kind_matches": visual["kind"] == production["kind"],
    }
    if not all(binding.values()):
        raise RenderPreparationError("The visual result is not the one this production was prepared from: "
                                     + ", ".join(k for k, ok in binding.items() if not ok))
    approval = None
    if revision is not None:
        from studioflow_ai.visual.review_edit import verify_revision, visual_approval
        record, _ = verify_revision(Path(visual_result).resolve())
        found = visual_approval(Path(visual_result).resolve().parent.parent, record)
        approval = None if found is None else found.model_dump(mode="json")
    if require_visual_approval and approval is None:
        raise RenderPreparationError("Mastering requires the owner's recorded visual approval of this review revision "
                                     "(scripts.review_edit approve).")
    review = verify_review_video(review_video, manifest_file)  # identity of audio + all production checks
    return {"manifest": manifest, "visual": visual, "binding": binding, "visual_approval": approval, "review": review}


def master_production(review_video: Path, manifest_file: Path, visual_result: Path, *, export_root: Path = EXPORTS,
                      settings: MasteringSettings | None = None, spot_check=visual_spot_check,
                      require_visual_approval: bool = True) -> dict:
    """Preflight, then master into a NEW export folder and verify the master."""
    settings = settings or MasteringSettings()
    review_video, manifest_file = Path(review_video), Path(manifest_file)
    pre = preflight(review_video, manifest_file, visual_result, require_visual_approval=require_visual_approval)
    manifest = pre["manifest"]
    output_dir = export_directory(manifest, export_root)
    if output_dir.exists():
        raise MasteringError("The export folder already exists; nothing was overwritten.")
    spot = spot_check(review_video, manifest_file, default_spot_frames(manifest_file)) if spot_check else None
    if spot is not None and not spot["passed"]:
        raise MasteringError("The review MP4 does not match renders of its production manifest (visual spot check).")
    review_sha = file_sha256(review_video)
    output_dir.mkdir(parents=True)
    master = output_dir / MASTER_NAME
    mastering = master_video(review_video, master, manifest_file, settings)  # also writes final-master.json
    narration = manifest_file.parent / "narration.wav"
    content = audio_content_report(master, narration, captions=manifest["captions"]["items"])
    independent = ebur128(master)
    after = mastering["loudness"]["after"]
    content_checks = {k: v for k, v in content["checks"].items() if k != "narration_level_preserved"}  # mastering changes level by design
    checks = {
        **{f"mastering:{k}": v for k, v in mastering["verification"]["checks"].items()},
        "loudness_range_within_target": after["loudness_range_lu"] <= settings.loudness_range_lu,
        "independent_integrated_on_target":
            abs(independent["integrated_lufs"] - settings.integrated_lufs) <= settings.integrated_tolerance_lu,
        "independent_true_peak_within_target": independent["true_peak_dbtp"] <= settings.true_peak_dbtp,
        "independent_loudness_range_within_target": independent["loudness_range_lu"] <= settings.loudness_range_lu,
        **{f"audio_content:{k}": v for k, v in content_checks.items()},
        "decoded_frames_match_manifest": mastering["probe"]["after"]["video"]["frames"] == manifest["video"]["duration_in_frames"],
        "review_video_unchanged": file_sha256(review_video) == review_sha,
    }
    report = {
        "schema": REPORT_SCHEMA, "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "mastered_verified" if all(checks.values()) else "verification_failed",
        "export_directory": str(output_dir.resolve()),
        "review_video": {"path": str(review_video.resolve()), "sha256": review_sha,
                         "preflight_checks": pre["review"]["checks"], "audio_content": pre["review"]["audio_content"]},
        "production_manifest": {"path": str(manifest_file.resolve()), "sha256": file_sha256(manifest_file)},
        "visual": {"result": str(Path(visual_result).resolve()), "kind": pre["visual"]["kind"],
                   "production_id": str(pre["visual"]["production_id"]), "revision": pre["visual"]["revision"],
                   "binding_checks": pre["binding"], "visual_approval": pre["visual_approval"]},
        "visual_spot_check": spot,
        "master": {"path": str(master.resolve()), "sha256": file_sha256(master), "bytes": master.stat().st_size,
                   "mastering_manifest": str(master.with_suffix(".json").resolve())},
        "loudness": {"targets": {"integrated_lufs": settings.integrated_lufs, "true_peak_dbtp": settings.true_peak_dbtp,
                                 "loudness_range_lu": settings.loudness_range_lu},
                     "before": mastering["loudness"]["before"], "after_loudnorm": after, "after_ebur128": independent,
                     "normalization_type": mastering["loudness"]["normalization_type"]},
        "master_audio_content": content["measures"],
        "verification": {"passed": all(checks.values()), "checks": checks},
        "approvals": {"visual": "approved" if pre["visual_approval"] else "not_recorded",
                      "mastering": "verified" if all(checks.values()) else "failed",
                      "publication": "not_authorized"},
    }
    (output_dir / "mastering-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report
