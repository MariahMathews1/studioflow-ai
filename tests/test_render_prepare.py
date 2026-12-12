"""Phase 4.1 renderer asset preparation: identity checks, read-only originals, manifest."""

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from scripts.demo_workflow import make_demo_workflow
from scripts.prepare_render import main as prepare_main
from studioflow_ai.captions import CaptionGrouping, CaptionStyle, FakeRecognizer, RecognizedWord, generate_captions
from studioflow_ai.narration import FakeNarrationProvider, NarrationSettings, generate_narration, record_approval
from studioflow_ai.providers import MockAIProvider
from studioflow_ai.render import MANIFEST_SCHEMA, RenderPreparationError, prepare_render_assets
from studioflow_ai.storage import WorkspaceRepository
from studioflow_ai.storyboard import StoryboardAgent
from studioflow_ai.storyboard.service import (
    ExecutionRecord, demo_draft, load_inputs, production_directory, save_failure, save_result, start_execution,
)
from studioflow_ai.providers import InvalidResponseError


FFPROBE = shutil.which("ffprobe")


def even_words(text: str, duration: float) -> list[RecognizedWord]:
    tokens = text.split()
    step = duration / len(tokens)
    return [RecognizedWord(t.strip(",.?!:;"), k * step, (k + 0.8) * step, 0.95) for k, t in enumerate(tokens)]


@unittest.skipUnless(FFPROBE, "FFprobe is required to build measured narration fixtures")
class RenderPreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name) / "data"
        self.output = Path(self.temp.name) / "renderer" / "public" / "prepared" / "current"
        self.workspace = self.data / "workspace.sqlite3"
        self.addCleanup(patch.stopall)
        patch("socket.create_connection", side_effect=AssertionError("Network forbidden")).start()
        patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")).start()
        workflow, request = make_demo_workflow("awaiting_human_review")
        result = workflow.run(request)
        with WorkspaceRepository(self.workspace) as repo:
            repo.register_project(request.project_id, request.topic, content_category=request.content_category)
            repo.save_run(result)
            script = result.scriptwriting.script
            self.ids = {"workflow_id": result.workflow_id, "script_id": script.id, "revision": script.revision}
            record_approval(repo, self.data, approved_by="Owner", **self.ids)
            manifest, _, _ = generate_narration(repo, self.data, FakeNarrationProvider(),
                                                settings=NarrationSettings(), **self.ids)
            self.inputs = load_inputs(repo, self.data, narration_fingerprint=manifest.fingerprint, **self.ids)
        self.manifest = manifest
        self.execution_id = self.save_storyboard()
        by_file = {Path(s.file).name: s for s in manifest.segments}
        recognizer = FakeRecognizer(lambda p: even_words(by_file[p.name].narration_text,
                                                         by_file[p.name].measured_duration_seconds))
        self.track, _, _ = generate_captions(self.data, self.inputs, recognizer, grouping=CaptionGrouping(),
                                             style=CaptionStyle())

    def save_storyboard(self, *, fail=False):
        execution_id = uuid4()
        m = self.manifest
        record = ExecutionRecord(
            execution_id=execution_id, kind="mock_demo", project_id=m.project_id, workflow_id=m.workflow_id,
            script_id=m.script_id, script_revision=m.script_revision, script_sha256=m.script_sha256,
            narration_fingerprint=m.fingerprint, narration_sha256=m.narration_sha256, provider="mock",
            model="mock-v1", max_output_tokens=8192, spending_ledger_path=None, started_at=datetime.now(timezone.utc))
        execution = start_execution(production_directory(self.data, m), record)
        if fail:
            save_failure(execution, InvalidResponseError())
        else:
            provider = MockAIProvider([demo_draft(self.inputs.script).model_dump_json()])
            save_result(execution, StoryboardAgent(provider).run(self.inputs.request(execution_id=execution_id)))
        return execution_id

    def originals(self):
        return {str(p): sha256(p.read_bytes()).hexdigest() for folder in ("narration", "storyboards", "captions")
                for p in sorted((self.data / folder).rglob("*")) if p.is_file()}

    def prepare(self, **overrides):
        options = {"storyboard_execution_id": self.execution_id, "caption_fingerprint": self.track.fingerprint,
                   "output": self.output, **overrides}
        return prepare_render_assets(self.data, self.inputs, **options)

    def test_prepares_manifest_and_audio_copy_without_touching_originals(self):
        before = self.originals()
        summary = self.prepare()
        self.assertEqual(self.originals(), before)
        manifest = json.loads((self.output / "render-manifest.json").read_text())
        self.assertEqual(manifest["schema"], MANIFEST_SCHEMA)
        identity = manifest["identity"]
        self.assertEqual((identity["script_id"], identity["script_revision"], identity["narration_fingerprint"],
                          identity["storyboard_execution_id"], identity["caption_fingerprint"]),
                         (str(self.manifest.script_id), self.manifest.script_revision, self.manifest.fingerprint,
                          str(self.execution_id), self.track.fingerprint))
        self.assertEqual(manifest["video"]["duration_in_frames"], self.track.total_frames)
        self.assertEqual(manifest["scenes"][-1]["end_frame"], manifest["video"]["duration_in_frames"])
        self.assertEqual(manifest["captions"]["style"]["area"], {"x": 72, "y": 1320, "width": 936, "height": 260})
        self.assertEqual(" ".join(c["text"] for c in manifest["captions"]["items"]),
                         " ".join(c.text for c in self.track.captions))
        self.assertEqual(sha256((self.output / "narration.wav").read_bytes()).hexdigest(),
                         self.manifest.narration_sha256)
        self.assertTrue(manifest["provenance"]["storyboard_is_simulated"])
        self.assertEqual(manifest["provenance"]["publication_status"], "not_authorized")
        self.assertFalse(summary["originals_modified"])
        self.prepare()  # Re-preparation replaces the derived copy cleanly.
        self.assertEqual(sorted(p.name for p in self.output.iterdir()), ["narration.wav", "render-manifest.json"])

    def test_rejects_missing_failed_or_mismatched_inputs(self):
        cases = {
            "unknown storyboard": {"storyboard_execution_id": uuid4()},
            "failed storyboard": {"storyboard_execution_id": self.save_storyboard(fail=True)},
            "unknown captions": {"caption_fingerprint": "0" * 16},
        }
        for name, overrides in cases.items():
            with self.subTest(name), self.assertRaises(RenderPreparationError):
                self.prepare(**overrides)
        self.assertFalse(self.output.exists())

    def test_rejects_edited_caption_or_storyboard_identity(self):
        caption_dir = next((self.data / "captions").rglob("captions.srt")).parent
        (caption_dir / "captions.srt").write_text("edited", encoding="utf-8")
        with self.assertRaises(RenderPreparationError):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_storyboard_for_other_narration_is_rejected(self):
        path = next((self.data / "storyboards").rglob("storyboard.json"))
        data = json.loads(path.read_text())
        data["storyboard"]["narration_sha256"] = "b" * 64
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(RenderPreparationError):
            self.prepare()

    def test_command_reports_errors_safely(self):
        from contextlib import redirect_stdout
        from io import StringIO
        output = StringIO()
        with redirect_stdout(output):
            code = prepare_main([
                "--workspace", str(self.workspace), "--data-dir", str(self.data), "--output", str(self.output),
                "--workflow-id", str(self.ids["workflow_id"]), "--script-id", str(self.ids["script_id"]),
                "--revision", str(self.ids["revision"]), "--narration-fingerprint", self.manifest.fingerprint,
                "--storyboard-execution", str(self.execution_id), "--caption-fingerprint", self.track.fingerprint,
            ])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue())["scenes"], len(self.manifest.segments))


if __name__ == "__main__":
    unittest.main()
