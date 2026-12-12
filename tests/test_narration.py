"""Phase 3.1 narration: approval, exact revisions, ordered audio, timing, provider independence."""

from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4
import wave

from scripts.demo_workflow import make_demo_workflow
from scripts.narration import main as narration_main
from studioflow_ai.narration import (
    ApprovalNotAllowedError, ApprovalRequiredError, ExistingOutputError, FFprobeError,
    FakeNarrationProvider, KokoroNarrationProvider, NarrationError, NarrationManifest,
    NarrationModelMissingError, NarrationProviderError, NarrationSettings, ScriptMismatchError,
    generate_narration, generate_sample, list_approvals, measure_duration, plan_narration,
    record_approval, script_sha256, timing_report,
)
from studioflow_ai.storage import WorkspaceRepository


ROOT = Path(__file__).resolve().parents[1]
FFPROBE = shutil.which("ffprobe")


class NarrationTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name)
        self.repo = WorkspaceRepository(self.data / "workspace.sqlite3")
        self.addCleanup(self.repo.close)
        self.run_result = self.save("awaiting_human_review")
        self.script = self.run_result.scriptwriting.script
        self.ids = {"workflow_id": self.run_result.workflow_id, "script_id": self.script.id,
                    "revision": self.script.revision}
        self.settings = NarrationSettings()
        self.addCleanup(patch.stopall)
        patch("socket.create_connection", side_effect=AssertionError("Network forbidden")).start()
        patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")).start()

    def save(self, scenario):
        workflow, request = make_demo_workflow(scenario)
        result = workflow.run(request)
        self.repo.register_project(request.project_id, request.topic,
                                   content_category=request.content_category)
        self.repo.save_run(result)
        return result

    def approve(self, **overrides):
        return record_approval(self.repo, self.data, **{"approved_by": "Owner", **self.ids, **overrides})

    def generate(self, provider=None, **kwargs):
        return generate_narration(self.repo, self.data, provider or FakeNarrationProvider(),
                                  settings=kwargs.pop("settings", self.settings), **self.ids, **kwargs)


class ApprovalTests(NarrationTestCase):
    def test_approval_identifies_exact_saved_script_and_preserves_artifacts(self):
        before = self.repo.load_run(self.run_result.workflow_id)
        record, created = self.approve(notes="Reviewed script text.")
        self.assertTrue(created)
        self.assertEqual((record.approval.script_id, record.approval.script_revision, record.workflow_id),
                         (self.script.id, self.script.revision, self.run_result.workflow_id))
        self.assertEqual(record.script_sha256, script_sha256(self.script))
        self.assertEqual((record.scope, record.publication_status),
                         ("narration_development_only", "not_authorized"))
        after = self.repo.load_run(self.run_result.workflow_id)
        self.assertEqual(before, after)
        self.assertEqual(after.result.human_approval, "not_approved")  # Saved snapshot untouched.

    def test_repeat_approval_is_idempotent_and_history_is_append_only(self):
        first, _ = self.approve()
        second, created = self.approve()
        self.assertFalse(created)
        self.assertEqual(first, second)
        self.assertEqual(list_approvals(self.data, self.script.project_id), (first,))

    def test_wrong_script_id_or_revision_is_rejected(self):
        for overrides in ({"revision": self.script.revision + 1}, {"script_id": uuid4()}):
            with self.subTest(overrides=overrides), self.assertRaises(ScriptMismatchError):
                self.approve(**overrides)
        self.assertEqual(list_approvals(self.data, self.script.project_id), ())

    def test_scripts_with_blocking_or_incomplete_review_cannot_be_approved(self):
        for scenario in ("revision_required", "review_incomplete"):
            result = self.save(scenario)
            script = result.scriptwriting.script
            with self.subTest(scenario=scenario), self.assertRaises(ApprovalNotAllowedError):
                record_approval(self.repo, self.data, workflow_id=result.workflow_id,
                                script_id=script.id, revision=script.revision, approved_by="Owner")

    def test_blank_approver_is_rejected(self):
        with self.assertRaises(NarrationError):
            self.approve(approved_by="  ")

    def test_tampered_approval_record_fails_safely(self):
        record, _ = self.approve()
        path = self.data / "approvals" / str(self.script.project_id) / f"{record.approval.id}.json"
        path.write_text("{}", encoding="utf-8")
        with self.assertRaises(NarrationError):
            self.generate()


@unittest.skipUnless(FFPROBE, "FFprobe is required for measured narration timing")
class GenerationTests(NarrationTestCase):
    def test_generation_requires_approval(self):
        provider = FakeNarrationProvider()
        with self.assertRaises(ApprovalRequiredError):
            self.generate(provider)
        self.assertEqual(provider.calls, [])
        self.assertFalse((self.data / "narration").exists())

    def test_ordered_segments_verbatim_text_and_manifest(self):
        self.approve()
        provider = FakeNarrationProvider()
        settings = NarrationSettings(voice="af_bella", speed=1.25, pause_seconds=0.5)
        manifest, directory, reused = self.generate(provider, settings=settings)
        self.assertFalse(reused)
        self.assertEqual([call[0] for call in provider.calls],
                         [segment.narration_text for segment in self.script.segments])
        self.assertTrue(all(call[1:] == ("af_bella", 1.25) for call in provider.calls))
        saved = NarrationManifest.model_validate_json((directory / "narration.json").read_text())
        self.assertEqual(saved, manifest)
        self.assertEqual((saved.script_id, saved.script_revision, saved.workflow_id),
                         (self.script.id, self.script.revision, self.run_result.workflow_id))
        self.assertEqual((saved.settings.voice, saved.settings.speed), ("af_bella", 1.25))
        self.assertEqual((saved.ai_generated, saved.synthetic_voice, saved.disclosure_review,
                          saved.publication_status), (True, True, "pending", "not_authorized"))
        self.assertTrue(saved.model.is_fake)
        self.assertEqual(saved.workflow_is_simulated, self.run_result.is_simulated)
        self.assertEqual([s.file for s in saved.segments],
                         [f"segments/{i:02d}.wav" for i in range(1, len(self.script.segments) + 1)])
        for segment in saved.segments:
            self.assertTrue((directory / segment.file).is_file())
        with wave.open(str(directory / "narration.wav")) as audio:
            self.assertEqual((audio.getnchannels(), audio.getsampwidth()), (1, 2))

    def test_timing_is_measured_contiguous_and_includes_pauses(self):
        self.approve()
        manifest, directory, _ = self.generate(settings=NarrationSettings(pause_seconds=0.5))
        segments = manifest.segments
        self.assertEqual(segments[0].start_seconds, 0.0)
        for previous, current in zip(segments, segments[1:]):
            self.assertAlmostEqual(current.start_seconds - previous.end_seconds, 0.5, places=2)
        for segment in segments:
            self.assertAlmostEqual(segment.measured_duration_seconds,
                                   measure_duration(directory / segment.file), places=3)
        total = measure_duration(directory / "narration.wav")
        self.assertAlmostEqual(manifest.timing.measured_duration_seconds, total, places=3)
        self.assertAlmostEqual(segments[-1].end_seconds, total, delta=0.01)

    def test_identical_narration_is_reused_and_force_preserves_old_output(self):
        self.approve()
        first, directory, _ = self.generate()
        provider = FakeNarrationProvider()
        again, same, reused = self.generate(provider)
        self.assertTrue(reused)
        self.assertEqual((again, same, provider.calls), (first, directory, []))
        _, forced_directory, reused = self.generate(force=True)
        self.assertFalse(reused)
        self.assertEqual(forced_directory, directory)
        self.assertEqual(len(list(directory.parent.glob(f"{directory.name}.superseded-*"))), 1)

    def test_changed_settings_produce_a_separate_output(self):
        self.approve()
        _, first, _ = self.generate()
        _, second, _ = self.generate(settings=NarrationSettings(speed=1.1))
        self.assertNotEqual(first, second)

    def test_modified_existing_output_is_not_silently_reused(self):
        self.approve()
        _, directory, _ = self.generate()
        (directory / "narration.wav").write_bytes(b"edited")
        with self.assertRaises(ExistingOutputError):
            self.generate()

    def test_provider_failure_saves_nothing(self):
        self.approve()
        with self.assertRaises(NarrationProviderError):
            self.generate(FakeNarrationProvider(fail_on_call=3))
        root = self.data / "narration"
        self.assertEqual([p for p in root.rglob("*") if p.is_file()], [])

    def test_missing_ffprobe_saves_nothing(self):
        self.approve()
        with self.assertRaises(FFprobeError):
            self.generate(ffprobe=str(self.data / "missing-ffprobe"))
        self.assertEqual(list((self.data / "narration").rglob("narration.json")), [])

    def test_sample_rate_mismatch_is_a_provider_failure(self):
        self.approve()
        provider = FakeNarrationProvider()
        provider.provenance = lambda: FakeNarrationProvider(sample_rate=24_000).provenance()
        with self.assertRaises(NarrationProviderError):
            self.generate(provider)

    def test_voice_sample(self):
        payload = generate_sample(self.data, FakeNarrationProvider(), self.settings, text="A test.")
        self.assertTrue(Path(payload["sample_file"]).is_file())
        self.assertGreater(payload["measured_duration_seconds"], 0)
        self.assertTrue(payload["ai_generated"])
        with self.assertRaises(NarrationError):
            generate_sample(self.data, FakeNarrationProvider(), self.settings, text=" ")


class TimingAndPlanTests(NarrationTestCase):
    def test_target_range_is_reported_not_enforced(self):
        self.assertEqual(timing_report(64.9, 70, 75).status, "too_short")
        self.assertEqual(timing_report(90.1, 70, 75).status, "too_long")
        report = timing_report(72.0, 71.6, 75)
        self.assertTrue(report.fits_target)
        self.assertEqual(report.status, "within_target")

    def test_plan_loads_no_model_and_writes_nothing(self):
        plan = plan_narration(self.repo, self.data, settings=self.settings, **self.ids)
        self.assertFalse(plan["ready_to_generate"])
        self.assertEqual([s["narration_text"] for s in plan["segments"]],
                         [s.narration_text for s in self.script.segments])
        self.assertFalse((self.data / "narration").exists())
        self.approve()
        self.assertTrue(plan_narration(self.repo, self.data, settings=self.settings,
                                       **self.ids)["ready_to_generate"])

    def test_settings_validation(self):
        for bad in ({"speed": 3.0}, {"voice": "Heart"}, {"pause_seconds": -1.0}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                NarrationSettings(**bad)


class ProviderIndependenceTests(unittest.TestCase):
    def test_package_and_cli_import_without_kokoro_or_torch(self):
        code = ("import sys, studioflow_ai.narration, scripts.narration; "
                "print(sorted(m for m in sys.modules if m.split('.')[0] in "
                "{'torch','kokoro','misaki','numpy','huggingface_hub'}))")
        output = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True,
                                text=True, timeout=60, check=True).stdout
        self.assertEqual(output.strip(), "[]")

    def test_kokoro_provider_rejects_mismatched_voice_before_import(self):
        with self.assertRaises(NarrationError):
            KokoroNarrationProvider(voice="bf_emma", lang_code="a")

    def test_kokoro_provider_missing_is_a_safe_error(self):
        with patch.dict(sys.modules, {"numpy": None}), \
                patch.dict("os.environ", {}, clear=False):
            with self.assertRaises(NarrationModelMissingError):
                KokoroNarrationProvider(voice="af_heart")


@unittest.skipUnless(FFPROBE, "FFprobe is required for measured narration timing")
class CommandTests(NarrationTestCase):
    def cli(self, *args):
        output = StringIO()
        with redirect_stdout(output):
            code = narration_main(
                ["--workspace", str(self.data / "workspace.sqlite3"), "--data-dir", str(self.data), *args],
                provider_factory=lambda settings, device: FakeNarrationProvider(),
            )
        return code, json.loads(output.getvalue())

    def script_args(self):
        return ["--workflow-id", str(self.ids["workflow_id"]), "--script-id",
                str(self.ids["script_id"]), "--revision", str(self.ids["revision"])]

    def test_plan_approve_and_generate_commands(self):
        code, payload = self.cli("generate", *self.script_args())
        self.assertEqual((code, payload["error"]), (1, "ApprovalRequiredError"))
        code, payload = self.cli("plan", *self.script_args())
        self.assertEqual((code, payload["ready_to_generate"]), (0, False))
        code, payload = self.cli("approve", *self.script_args(), "--approved-by", "Owner")
        self.assertEqual((code, payload["created"]), (0, True))
        self.assertIn("publication is not authorized", payload["authorizes"])
        code, payload = self.cli("generate", *self.script_args(), "--voice", "af_heart", "--speed", "1.0")
        self.assertEqual(code, 0)
        self.assertTrue(Path(payload["narration_file"]).is_file())
        self.assertIn("fits_target", payload["timing"])
        code, payload = self.cli("generate", *self.script_args())
        self.assertTrue(payload["reused_existing"])
        code, payload = self.cli("approvals", "--project-id", str(self.script.project_id))
        self.assertEqual(len(payload["approvals"]), 1)

    def test_invalid_speed_and_missing_workspace(self):
        code, payload = self.cli("plan", *self.script_args(), "--speed", "9")
        self.assertEqual((code, payload["error"]), (1, "ConfigurationError"))
        output = StringIO()
        with redirect_stdout(output):
            code = narration_main(["--workspace", str(self.data / "missing.sqlite3"),
                                   "plan", *self.script_args()])
        self.assertEqual(code, 1)
        self.assertFalse((self.data / "missing.sqlite3").exists())


if __name__ == "__main__":
    unittest.main()
