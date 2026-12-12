"""Phase 4.4 mastering: loudness parsing, settings, and an end-to-end synthetic master."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from scripts.master_video import main as master_main
from studioflow_ai.render.master import (
    MASTER_SCHEMA, MasteringError, MasteringSettings, SoundtrackSpec, file_sha256, loudnorm_second_pass, master_video,
    parse_loudnorm,
)


class LoudnormParsingAndSettingsTests(unittest.TestCase):
    def test_parses_the_last_loudnorm_block_as_numbers(self):
        stderr = ('[Parsed_loudnorm_0 @ 0x1] \n{\n "input_i" : "-30.00",\n "input_tp" : "-28.10"\n}\n'
                  'noise\n{\n "input_i" : "-22.36",\n "input_tp" : "-2.59",\n "normalization_type" : "dynamic"\n}\n')
        self.assertEqual(parse_loudnorm(stderr), {"input_i": -22.36, "input_tp": -2.59, "normalization_type": "dynamic"})
        with self.assertRaises(MasteringError):
            parse_loudnorm("no measurements here")

    def test_defaults_are_the_channel_targets_and_validate(self):
        settings = MasteringSettings()
        settings.validate()
        self.assertEqual((settings.integrated_lufs, settings.true_peak_dbtp, settings.loudness_range_lu), (-16.0, -2.0, 7.0))
        self.assertEqual(settings.limiter_true_peak, -2.5)

    def test_rejects_unsafe_settings_and_any_soundtrack(self):
        for bad in [MasteringSettings(integrated_lufs=-2), MasteringSettings(true_peak_dbtp=1),
                    MasteringSettings(loudness_range_lu=0), MasteringSettings(true_peak_margin_db=5),
                    MasteringSettings(audio_bitrate="lots"), MasteringSettings(sample_rate=44100),
                    MasteringSettings(soundtrack=SoundtrackSpec(Path("music.wav"), "license-123"))]:
            with self.subTest(bad=bad), self.assertRaises(MasteringError):
                bad.validate()

    def test_second_pass_uses_measured_values_without_retiming(self):
        measured = {"integrated_lufs": -22.36, "true_peak_dbtp": -2.59, "loudness_range_lu": 2.9,
                    "threshold_lufs": -32.7, "target_offset_lu": 0.15}
        af = loudnorm_second_pass(measured, MasteringSettings())
        for part in ("I=-16.0", "TP=-2.5", "LRA=7.0", "measured_I=-22.36", "measured_TP=-2.59", "measured_LRA=2.9",
                     "measured_thresh=-32.7", "offset=0.15", "linear=true", "aresample=48000"):
            self.assertIn(part, af)
        for retime in ("atempo", "asetrate", "atrim", "apad"):
            self.assertNotIn(retime, af)


TOOLS = shutil.which("ffmpeg") and shutil.which("ffprobe")


@unittest.skipUnless(TOOLS, "FFmpeg and FFprobe are required for the end-to-end mastering test")
class MasteringEndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.review = cls.root / "review.mp4"
        # 4 s, 1080x1920 @ 30 fps (120 frames), quiet stereo tone: a stand-in for the rendered review MP4.
        subprocess.run([
            "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0B1220:s=1080x1920:r=30:d=4",
            "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000:duration=4",
            "-filter_complex", "[1:a]volume=-24dB,aformat=channel_layouts=stereo[a]", "-map", "0:v", "-map", "[a]",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000",
            str(cls.review)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def render_manifest(self, frames=120):
        path = self.root / f"render-manifest-{frames}.json"
        path.write_text(json.dumps({
            "identity": {"project_id": "p", "workflow_id": "w", "script_id": "s", "script_revision": 1,
                         "script_sha256": "a" * 64, "narration_fingerprint": "f" * 16, "narration_sha256": "b" * 64,
                         "storyboard_id": "sb", "storyboard_execution_id": "e", "caption_fingerprint": "c" * 16},
            "video": {"fps": 30, "duration_in_frames": frames, "narration_duration_seconds": 3.9},
            "audio": {"voice": "af_heart", "model": "hexgrad/Kokoro-82M", "sha256": "b" * 64},
            "provenance": {"narration_notice": "AI-generated synthetic narration.", "storyboard_review_status": "unreviewed",
                           "captions_review_status": "unreviewed", "publication_status": "not_authorized"},
        }), encoding="utf-8")
        return path

    def test_masters_to_targets_with_identical_video_and_a_manifest(self):
        output = self.root / "out" / "mastered.mp4"
        before = file_sha256(self.review)
        manifest = master_video(self.review, output, self.render_manifest())
        self.assertEqual(file_sha256(self.review), before)
        self.assertEqual(manifest["schema"], MASTER_SCHEMA)
        self.assertEqual(manifest["status"], "verified_pending_owner_review")
        self.assertTrue(all(manifest["verification"]["checks"].values()), manifest["verification"]["checks"])
        after = manifest["loudness"]["after"]
        self.assertAlmostEqual(after["integrated_lufs"], -16.0, delta=0.5)
        self.assertLessEqual(after["true_peak_dbtp"], -2.0)
        self.assertLess(manifest["loudness"]["before"]["integrated_lufs"], -20)
        self.assertEqual(manifest["probe"]["after"]["video"]["frames"], 120)
        self.assertEqual(manifest["input"]["sha256"], before)
        self.assertEqual(manifest["output"]["sha256"], file_sha256(output))
        self.assertEqual(manifest["publication"]["status"], "not_authorized")
        self.assertIsNone(manifest["publication"]["authorized_by"])
        self.assertEqual(manifest["background_music"], {"enabled": False, "soundtrack": None})
        self.assertTrue(manifest["ai_disclosure"]["synthetic_narration"])
        self.assertEqual(manifest["identity"]["script_id"], "s")
        self.assertEqual(json.loads(output.with_suffix(".json").read_text()), manifest)
        self.assertEqual(sorted(p.name for p in output.parent.iterdir()), ["mastered.json", "mastered.mp4"])

        with self.assertRaisesRegex(MasteringError, "already exists"):
            master_video(self.review, output, self.render_manifest())
        master_video(self.review, output, self.render_manifest(), force=True)

    def test_refuses_to_overwrite_the_input_or_run_without_a_render_manifest(self):
        with self.assertRaisesRegex(MasteringError, "new file"):
            master_video(self.review, self.review, self.render_manifest(), force=True)
        with self.assertRaisesRegex(MasteringError, "render manifest"):
            master_video(self.review, self.root / "x.mp4", self.root / "missing.json")
        self.assertFalse((self.root / "x.mp4").exists())

    def test_command_reports_failed_verification_with_exit_code_1(self):
        output = self.root / "mismatch" / "mastered.mp4"
        stdout = StringIO()
        with redirect_stdout(stdout):
            code = master_main(["--input", str(self.review), "--output", str(output),
                                "--render-manifest", str(self.render_manifest(frames=121))])
        report = json.loads(stdout.getvalue())
        self.assertEqual(code, 1)
        self.assertEqual(report["failed_checks"], ["frame_count_matches_render_manifest"])
        self.assertEqual(report["publication"], "not_authorized")


if __name__ == "__main__":
    unittest.main()
