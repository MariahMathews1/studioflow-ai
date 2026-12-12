"""Phase 3.3 captions: alignment, timing validity, grouping, identity, provenance, failures."""

from contextlib import redirect_stdout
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

from pydantic import ValidationError

from scripts.captions import main as captions_main
from scripts.demo_workflow import make_demo_workflow
from studioflow_ai.captions import (
    CaptionError, CaptionGrouping, CaptionStyle, CaptionTrack, ExistingCaptionsError,
    FakeRecognizer, RecognizedWord, RecognizerError, RecognizerModelMissingError, WhisperRecognizer,
    align_segment, build_captions, generate_captions, group_words, load_track, normalize,
    script_tokens, to_srt, wrap,
)
from studioflow_ai.narration import FakeNarrationProvider, NarrationSettings, generate_narration, record_approval
from studioflow_ai.storage import WorkspaceRepository
from studioflow_ai.storyboard.contracts import Rect
from studioflow_ai.storyboard.service import load_inputs


ROOT = Path(__file__).resolve().parents[1]
FFPROBE = shutil.which("ffprobe")
SEGMENT = uuid4()


def even_words(text: str, duration: float, probability: float = 0.95) -> list[RecognizedWord]:
    tokens = text.split()
    step = duration / len(tokens)
    return [RecognizedWord(t.strip(",.?!:;"), k * step, (k + 0.8) * step, probability)
            for k, t in enumerate(tokens)]


class AlignmentTests(unittest.TestCase):
    def test_normalization_handles_punctuation_contractions_and_technical_terms(self):
        self.assertEqual(normalize("G-code,"), normalize("Gcode"))
        self.assertEqual(normalize("G-one"), normalize("G1"))
        self.assertEqual(normalize("aren’t"), normalize("aren't"))
        self.assertEqual(script_tokens("Hello — world."), ["Hello —", "world."])

    def test_exact_recognition_keeps_script_text_and_recognized_times(self):
        text = "Marlin queues a linear move."
        heard = even_words(text, 2.0)
        result = align_segment(SEGMENT, text, heard, 2.0)
        self.assertEqual([w.text for w in result.words], text.split())
        self.assertTrue(all(w.source == "recognized" for w in result.words))
        self.assertEqual([(w.start, w.end) for w in result.words], [(h.start, h.end) for h in heard])
        self.assertEqual(result.warnings, [])

    def test_splits_and_merges_align_without_false_mismatches(self):
        text = "A G-code G-one move along XYZ."
        heard = [RecognizedWord(w, i * 0.3, i * 0.3 + 0.25, 0.9)
                 for i, w in enumerate(["A", "G", "code", "G1", "move", "along", "X", "Y", "Z"])]
        result = align_segment(SEGMENT, text, heard, 3.0)
        words = {w.text: w for w in result.words}
        self.assertEqual((words["G-code"].start, words["G-code"].end), (heard[1].start, heard[2].end))
        self.assertEqual((words["XYZ."].start, words["XYZ."].end), (heard[6].start, heard[8].end))
        self.assertTrue(all(w.source == "recognized" for w in result.words))
        self.assertEqual([w.kind for w in result.warnings], [])

    def test_misrecognized_term_is_reported_but_script_text_kept(self):
        text = "In Klipper's command list"
        heard = even_words("In Clipper's command list", 2.0)
        result = align_segment(SEGMENT, text, heard, 2.0)
        self.assertEqual(result.words[1].text, "Klipper's")
        self.assertEqual(result.words[1].source, "partial_match")
        mismatch = [w for w in result.warnings if w.kind == "recognition_mismatch"]
        self.assertEqual((mismatch[0].script_text, mismatch[0].recognized_text), ("Klipper's", "Clipper's"))

    def test_missing_words_are_interpolated_and_labeled(self):
        text = "one two three four five"
        heard = [RecognizedWord("one", 0.0, 0.4, 0.9), RecognizedWord("five", 2.0, 2.4, 0.9)]
        result = align_segment(SEGMENT, text, heard, 3.0)
        middle = result.words[1:4]
        self.assertTrue(all(w.source == "interpolated" and w.confidence is None for w in middle))
        self.assertGreaterEqual(middle[0].start, 0.4)
        self.assertLessEqual(middle[-1].end, 2.0)
        self.assertIn("interpolated_timing", {w.kind for w in result.warnings})

    def test_unrecognized_segment_is_fully_estimated_within_duration(self):
        result = align_segment(SEGMENT, "nothing was heard here", [], 2.0)
        self.assertTrue(all(w.source == "interpolated" for w in result.words))
        self.assertEqual((result.words[0].start, result.words[-1].end), (0.0, 2.0))
        self.assertEqual([w.kind for w in result.warnings], ["segment_not_recognized"])

    def test_extra_words_low_confidence_and_out_of_range_times(self):
        heard = [RecognizedWord("um", 0.0, 0.1, 0.9), RecognizedWord("move", -0.5, 0.6, 0.2),
                 RecognizedWord("now", 0.4, 9.0, 0.9)]
        result = align_segment(SEGMENT, "move now", heard, 1.5)
        kinds = {w.kind for w in result.warnings}
        self.assertTrue({"extra_recognized_words", "low_confidence", "timing_adjusted"} <= kinds)
        self.assertEqual([w.text for w in result.words], ["move", "now"])
        previous = 0.0
        for word in result.words:
            self.assertGreaterEqual(word.start, previous)
            self.assertLessEqual(word.end, 1.5)
            previous = word.end


class GroupingTests(unittest.TestCase):
    TEXT = ("For a common filament printer, the journey starts with a digital model. Software "
            "called a slicer converts that model into layer-by-layer instructions for the printer.")

    def test_groups_respect_limits_wrap_and_avoid_orphans(self):
        texts = self.TEXT.split()
        for grouping in (CaptionGrouping(), CaptionGrouping(min_words=2, max_words=4, max_line_chars=20)):
            groups = group_words(texts, grouping, 2)
            self.assertEqual([i for g in groups for i in g], list(range(len(texts))))
            for group in groups:
                self.assertLessEqual(len(group), grouping.max_words)
                self.assertGreaterEqual(len(group), grouping.min_words)
                lines = wrap([texts[i] for i in group], grouping.max_line_chars, 2)
                self.assertTrue(lines and len(lines) <= 2 and all(len(l) <= grouping.max_line_chars for l in lines))

    def test_captions_are_ordered_non_overlapping_and_inside_duration(self):
        first, second = uuid4(), uuid4()
        a = align_segment(first, "How does a 3D printer know where to move?",
                          even_words("How does a 3D printer know where to move?", 3.0), 3.0)
        b = align_segment(second, self.TEXT, even_words(self.TEXT, 10.0), 10.0)
        captions = build_captions([(first, 1, 0.0, a.words), (second, 2, 3.25, b.words)],
                                  CaptionGrouping(), max_lines=2, duration=13.25)
        previous_end, previous_frame = 0.0, 0
        for caption in captions:
            self.assertGreaterEqual(caption.start_seconds, previous_end)
            self.assertGreaterEqual(caption.start_frame, previous_frame)
            self.assertGreater(caption.end_seconds, caption.start_seconds)
            previous_end, previous_frame = caption.end_seconds, caption.end_frame
        self.assertLessEqual(previous_end, 13.25)
        self.assertLessEqual(previous_frame, 398)
        self.assertEqual({c.segment_id for c in captions if c.segment_order == 1}, {first})
        self.assertEqual(" ".join(c.text for c in captions), "How does a 3D printer know where to move? " + self.TEXT)
        srt = to_srt(captions)
        self.assertTrue(srt.startswith("1\n00:00:00,000 --> 00:00:"))
        self.assertEqual(srt.count(" --> "), len(captions))

    def test_style_and_grouping_validation(self):
        self.assertEqual(CaptionStyle().area, Rect(x=72, y=1320, width=936, height=260))
        self.assertEqual((CaptionStyle().text_color, CaptionStyle().active_word_color), ("#F8FAFC", "#22D3EE"))
        for bad in (lambda: CaptionStyle(area=Rect(x=0, y=0, width=10, height=10)),
                    lambda: CaptionGrouping(min_words=5, max_words=3), lambda: CaptionStyle(font_px=200)):
            with self.assertRaises(ValidationError):
                bad()


@unittest.skipUnless(FFPROBE, "FFprobe is required to build measured narration fixtures")
class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name)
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
            self.manifest, _, _ = generate_narration(repo, self.data, FakeNarrationProvider(),
                                                     settings=NarrationSettings(), **self.ids)
            self.inputs = load_inputs(repo, self.data, narration_fingerprint=self.manifest.fingerprint, **self.ids)
        self.by_file = {Path(s.file).name: s for s in self.manifest.segments}

    def recognizer(self, **kwargs):
        return FakeRecognizer(lambda path: even_words(self.by_file[path.name].narration_text,
                                                      self.by_file[path.name].measured_duration_seconds), **kwargs)

    def generate(self, recognizer=None, **kwargs):
        return generate_captions(self.data, self.inputs, recognizer or self.recognizer(),
                                 grouping=CaptionGrouping(), style=CaptionStyle(), **kwargs)

    def test_generation_writes_validated_json_and_srt_with_provenance(self):
        recognizer = self.recognizer()
        track, directory, reused = self.generate(recognizer)
        self.assertFalse(reused)
        self.assertEqual([p.name for p in recognizer.calls],
                         [Path(s.file).name for s in self.manifest.segments])  # One call per segment.
        self.assertEqual(load_track(directory), track)
        self.assertEqual((track.script_id, track.script_revision, track.script_sha256, track.narration_fingerprint,
                          track.narration_sha256), (self.manifest.script_id, self.manifest.script_revision,
                                                    self.manifest.script_sha256, self.manifest.fingerprint,
                                                    self.manifest.narration_sha256))
        self.assertTrue(track.recognizer.is_fake)
        self.assertEqual(track.sync_status, "word_level_recognized")
        self.assertEqual([s.audio_sha256 for s in track.segments], [s.sha256 for s in self.manifest.segments])
        script_text = " ".join(s.narration_text for s in self.inputs.script.segments)
        self.assertEqual(" ".join(c.text for c in track.captions), " ".join(script_text.split()))
        offsets = {s.segment_id: s.start_seconds for s in self.manifest.segments}
        for caption in track.captions:
            self.assertGreaterEqual(caption.start_seconds, offsets[caption.segment_id] - 1e-6)
        self.assertLessEqual(track.captions[-1].end_seconds, self.manifest.timing.measured_duration_seconds)
        self.assertTrue((directory / "captions.srt").read_text().startswith("1\n"))

    def test_reuse_tamper_detection_and_force(self):
        _, directory, _ = self.generate()
        recognizer = self.recognizer()
        _, same, reused = self.generate(recognizer)
        self.assertTrue(reused)
        self.assertEqual((same, recognizer.calls), (directory, []))
        (directory / "captions.srt").write_text("edited", encoding="utf-8")
        with self.assertRaises(ExistingCaptionsError):
            self.generate()
        _, forced, reused = self.generate(force=True)
        self.assertFalse(reused)
        self.assertEqual(len(list(directory.parent.glob(f"{directory.name}.superseded-*"))), 1)

    def test_failures_save_nothing(self):
        with self.assertRaises(RecognizerError):
            self.generate(self.recognizer(fail_on="02.wav"))
        root = self.data / "captions"
        self.assertEqual([p for p in root.rglob("*") if p.is_file()] if root.exists() else [], [])
        (self.inputs.narration_directory / "segments" / "01.wav").write_bytes(b"changed")
        with self.assertRaises(CaptionError):
            self.generate()
        self.assertEqual(list(root.rglob("captions.json")) if root.exists() else [], [])

    def test_track_rejects_overlap_and_out_of_range(self):
        track, _, _ = self.generate()
        data = track.model_dump(mode="json")
        overlap = json.loads(json.dumps(data))
        overlap["captions"][1]["start_seconds"] = overlap["captions"][0]["start_seconds"]
        beyond = {**json.loads(json.dumps(data)), "narration_duration_seconds": 0.5}
        for broken in (overlap, beyond):
            with self.assertRaises(ValidationError):
                CaptionTrack.model_validate(broken)

    def test_whisper_refuses_without_verified_cached_model(self):
        with self.assertRaises(RecognizerModelMissingError):
            WhisperRecognizer(model_dir=self.data / "empty-model-cache")
        (self.data / "fake-cache").mkdir()
        (self.data / "fake-cache" / "base.en.pt").write_bytes(b"not the official checkpoint")
        with self.assertRaises(RecognizerModelMissingError):
            WhisperRecognizer(model_dir=self.data / "fake-cache")

    def cli(self, *args):
        identity = ["--workflow-id", str(self.ids["workflow_id"]), "--script-id", str(self.ids["script_id"]),
                    "--revision", str(self.ids["revision"]), "--narration-fingerprint", self.manifest.fingerprint]
        output = StringIO()
        with redirect_stdout(output):
            code = captions_main(["--workspace", str(self.workspace), "--data-dir", str(self.data),
                                  args[0], *identity, *args[1:]],
                                 recognizer_factory=lambda _dir: self.recognizer())
        return code, json.loads(output.getvalue())

    def test_commands(self):
        before = sorted(self.data.rglob("*"))
        code, payload = self.cli("plan")
        self.assertEqual((code, payload["recognition_performed"]), (0, False))
        self.assertEqual(sorted(self.data.rglob("*")), before)
        self.assertEqual(self.cli("show")[1]["captions"], None)
        code, payload = self.cli("generate", "--max-words", "5")
        self.assertEqual(code, 0)
        self.assertTrue(Path(payload["captions_srt"]).is_file())
        self.assertTrue(all(len(c["lines"]) <= 2 for c in payload["captions"]))
        code, payload = self.cli("show")
        self.assertEqual((code, payload["sync_status"]), (0, "word_level_recognized"))
        code, payload = self.cli("plan", "--min-words", "7", "--max-words", "3")
        self.assertEqual((code, payload["error"]), (1, "ConfigurationError"))


class IndependenceTests(unittest.TestCase):
    def test_imports_do_not_load_whisper_or_torch(self):
        code = ("import sys, studioflow_ai.captions, scripts.captions; print(sorted(m for m in sys.modules "
                "if m.split('.')[0] in {'torch','whisper','numba','numpy','tiktoken'}))")
        output = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                                timeout=60, check=True).stdout
        self.assertEqual(output.strip(), "[]")


if __name__ == "__main__":
    unittest.main()
