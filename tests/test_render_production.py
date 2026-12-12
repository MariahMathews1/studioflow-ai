"""Phase 5.5B generic production preparation: identities, integrity, isolation, timing."""

from contextlib import redirect_stdout
import copy
from hashlib import sha256
from io import StringIO
import json
import math
import random
from pathlib import Path
import subprocess
import unittest
from uuid import uuid4
import wave

from scripts.prepare_production import ide_copy_main, main as prepare_main, verify_main
from studioflow_ai.providers import MockAIProvider
from studioflow_ai.render import PRODUCTION_SCHEMA, RenderPreparationError, prepare_production
from studioflow_ai.render.master import video_stream_md5
from studioflow_ai.render.production import audio_content_report, ide_review_copy, verify_review_video, verify_timing
from studioflow_ai.visual.catalog import COMPONENTS
from studioflow_ai.visual.scene_agent import SceneOperation
from studioflow_ai.visual.scene_store import SceneStore
from studioflow_ai.visual.scene_workflow import run_scenes
from studioflow_ai.visual.service import load_inputs as load_visual_inputs
from tests import test_render_prepare


def scene_content(scene) -> str:
    """One catalog example per storyboard beat (generic; no topic-specific geometry)."""
    elements = []
    for number, beat in enumerate(scene.beats, start=1):
        element = copy.deepcopy(COMPONENTS[beat.component].example)
        element.update(element_id=f"e{number}", layer=number)
        for step in element["animations"]:
            step["beat_id"] = beat.beat_id
        if beat.is_illustrative_example:
            element["illustrative_label"] = "Example"
        elements.append(element)
    return json.dumps({"elements": elements, "object_bindings": []})


@unittest.skipUnless(test_render_prepare.FFPROBE, "FFprobe is required to build measured narration fixtures")
def speech_like(path: Path, seconds: float, seed: int = 7, rate: int = 24_000) -> None:
    """Deterministic syllable-like bursts with pauses: a varying envelope that
    lets content, level, offset and completeness checks discriminate."""
    rng, samples, total = random.Random(seed), [], round(seconds * rate)
    while len(samples) < total:
        length, amplitude = int(rate * rng.uniform(0.12, 0.25)), rng.uniform(6000, 14000)
        pitch = rng.uniform(120, 260)
        samples += [int(amplitude * math.sin(math.pi * i / length) * (0.7 * math.sin(2 * math.pi * pitch * i / rate)
                    + 0.3 * math.sin(2 * math.pi * 3 * pitch * i / rate))) for i in range(length)]
        samples += [0] * int(rate * rng.choice((0.05, 0.08, 0.12, 0.3)))
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1), out.setsampwidth(2), out.setframerate(rate)
        out.writeframes(b"".join(int(v).to_bytes(2, "little", signed=True) for v in samples[:total]))


def mux(path: Path, frames: int, audio: Path | None = None, audio_filter: str = "anull", audio_codec: str = "aac") -> Path:
    """A 1080x1920 H.264 review stand-in muxed with the given narration (or silence)."""
    seconds = frames / 30
    source = ["-i", str(audio)] if audio else ["-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={seconds}"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x0B1220:s=1080x1920:r=30", *source,
                    "-filter_complex", f"[1:a]{audio_filter},aresample=48000,pan=stereo|c0=c0|c1=c0,"
                                       f"apad=whole_dur={seconds},atrim=0:{seconds}[a]",
                    "-map", "0:v", "-map", "[a]", "-frames:v", str(frames), "-c:v", "libx264", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", "-c:a", audio_codec, "-ar", "48000", str(path)], check=True)
    return path


class ProductionPreparationTests(unittest.TestCase):
    def setUp(self):
        test_render_prepare.RenderPreparationTests.setUp(self)
        self.public = Path(self.temp.name) / "renderer" / "public"
        pilot = self.public / "prepared" / "current"
        pilot.mkdir(parents=True)
        (pilot / "render-manifest.json").write_text("pilot", encoding="utf-8")
        self.storyboard_file = next((self.data / "storyboards").rglob("storyboard.json"))
        request = load_visual_inputs(self.workspace, self.data, self.storyboard_file)
        self.operation = SceneOperation(request=request)
        self.store = SceneStore.create(self.data, self.operation)
        board = request.storyboard.storyboard
        provider = MockAIProvider([scene_content(scene) for scene in board.scenes])
        output = run_scenes(self.store, lambda *_: provider)
        self.assertEqual(output["status"], "awaiting_human_review")
        self.result_file = Path(output["result_file"])
        self.assembly_id = self.result_file.parent.parent.name

    save_storyboard = test_render_prepare.RenderPreparationTests.save_storyboard

    def files(self):
        return {str(p): sha256(p.read_bytes()).hexdigest() for p in sorted(self.data.rglob("*")) if p.is_file()}

    def prepare(self, **overrides):
        options = {"visual_result": self.result_file, "storyboard_execution_id": self.execution_id,
                   "caption_fingerprint": self.track.fingerprint, "public_dir": self.public, **overrides}
        return prepare_production(self.data, self.inputs, **options)

    def folder(self):
        return self.public / "prepared" / "productions" / str(self.manifest.project_id) / self.assembly_id

    def test_prepares_an_isolated_validated_production_without_touching_originals(self):
        before, pilot = self.files(), (self.public / "prepared" / "current" / "render-manifest.json").read_bytes()
        summary = self.prepare()
        self.assertEqual(self.files(), before)
        self.assertEqual((self.public / "prepared" / "current" / "render-manifest.json").read_bytes(), pilot)
        self.assertEqual(Path(summary["prepared_directory"]), self.folder().resolve())
        manifest = json.loads((self.folder() / "production-manifest.json").read_text())
        prefix = f"prepared/productions/{self.manifest.project_id}/{self.assembly_id}"
        self.assertEqual(manifest["schema"], PRODUCTION_SCHEMA)
        self.assertEqual(manifest["audio"]["file"], f"{prefix}/narration.wav")
        self.assertEqual(summary["manifest_static_path"], f"{prefix}/production-manifest.json")
        self.assertEqual(sha256((self.folder() / "narration.wav").read_bytes()).hexdigest(), self.manifest.narration_sha256)
        self.assertEqual(manifest["production"]["kind"], "scene_assembly")
        self.assertEqual(len(manifest["production"]["selected_attempt_ids"]), len(manifest["scenes"]))
        result = json.loads(self.result_file.read_text())
        self.assertEqual(manifest["visual"]["composition"], result["composition"])
        self.assertEqual(manifest["visual"]["outline"], result["outline"])
        self.assertTrue(manifest["provenance"]["composition_is_synthetic"])
        self.assertEqual(manifest["provenance"]["publication_status"], "not_authorized")
        self.assertIn("AI-generated", manifest["provenance"]["narration_notice"])
        # Timing has one authority: outline durations reproduce storyboard frames.
        cursor = 0
        for scene, outlined in zip(manifest["scenes"], manifest["visual"]["outline"]["scenes"]):
            for beat, planned in zip(scene["beats"], outlined["beats"]):
                self.assertEqual((beat["start_frame"], beat["end_frame"] - beat["start_frame"]), (cursor, planned["duration_frames"]))
                cursor = beat["end_frame"]
        self.assertEqual(cursor, manifest["video"]["duration_in_frames"])
        self.assertEqual(manifest["captions"]["items"][-1]["end_frame"] <= cursor, True)

    def test_other_productions_are_never_replaced(self):
        sibling = self.folder().parent / str(uuid4())
        sibling.mkdir(parents=True)
        (sibling / "production-manifest.json").write_text("other", encoding="utf-8")
        self.prepare()
        self.prepare()  # re-preparation replaces only its own derived folder
        self.assertEqual((sibling / "production-manifest.json").read_text(), "other")
        self.assertEqual(sorted(p.name for p in self.folder().iterdir()), ["narration.wav", "production-manifest.json"])

    def test_identity_mismatches_are_rejected(self):
        cases = {"unknown captions": {"caption_fingerprint": "0" * 16},
                 "other storyboard execution": {"storyboard_execution_id": self.save_storyboard()},
                 "unknown storyboard": {"storyboard_execution_id": uuid4()}}
        for name, overrides in cases.items():
            with self.subTest(name), self.assertRaises(RenderPreparationError):
                self.prepare(**overrides)
        self.assertFalse(self.folder().exists())

    def test_stale_or_incomplete_assemblies_are_rejected(self):
        board = self.operation.request.storyboard.storyboard
        scene = board.scenes[0]
        run_scenes(self.store, lambda *_: MockAIProvider([scene_content(scene)]), scene_id=scene.scene_id, regenerate=True)
        with self.assertRaisesRegex(RenderPreparationError, "stale"):
            self.prepare()
        self.assertFalse(self.folder().exists())

    def test_tampered_exports_or_results_are_rejected(self):
        exported = self.result_file.parent / "renderer-input.json"
        data = json.loads(exported.read_text())
        data["composition"]["scenes"][0]["elements"][0]["box"]["x"] += 4
        original = exported.read_text()
        exported.write_text(json.dumps(data))
        with self.assertRaisesRegex(RenderPreparationError, "differs"):
            self.prepare()
        exported.write_text(original)
        result = json.loads(self.result_file.read_text())
        result["composition"]["scenes"][0]["elements"][0]["box"]["x"] += 4
        self.result_file.write_text(json.dumps(result))
        with self.assertRaises(RenderPreparationError):
            self.prepare()

    def test_timing_must_reproduce_the_storyboard_frames(self):
        board = self.operation.request.storyboard.storyboard
        outline = json.loads(self.result_file.read_text())["outline"]
        verify_timing(board, outline)
        shifted = copy.deepcopy(outline)
        shifted["scenes"][0]["beats"][0]["duration_frames"] += 1
        with self.assertRaises(RenderPreparationError):
            verify_timing(board, shifted)
        reordered = copy.deepcopy(outline)
        reordered["scenes"].reverse()
        with self.assertRaises(RenderPreparationError):
            verify_timing(board, reordered)

    def test_command_and_rendered_video_verification(self):
        args = ["--workspace", str(self.workspace), "--data-dir", str(self.data), "--public-dir", str(self.public),
                "--workflow-id", str(self.ids["workflow_id"]), "--script-id", str(self.ids["script_id"]),
                "--revision", str(self.ids["revision"]), "--narration-fingerprint", self.manifest.fingerprint,
                "--storyboard-execution", str(self.execution_id), "--caption-fingerprint", self.track.fingerprint,
                "--visual-result", str(self.result_file)]
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(prepare_main(args), 0)
        manifest_file = Path(json.loads(out.getvalue())["manifest_file"])
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(prepare_main([*args[:-1], str(self.result_file.parent / "missing.json")]), 1)
        self.assertEqual(json.loads(out.getvalue())["error"], "RenderPreparationError")
        manifest, narration = json.loads(manifest_file.read_text()), manifest_file.parent / "narration.wav"
        frames = manifest["video"]["duration_in_frames"]
        # The fake narration is a quiet constant tone; use speech-like narration so content checks can discriminate.
        speech_like(narration, frames / 30)
        manifest["audio"]["sha256"] = sha256(narration.read_bytes()).hexdigest()
        manifest_file.write_text(json.dumps(manifest), encoding="utf-8")
        video = mux(Path(self.temp.name) / "review.mp4", frames, narration)
        report = verify_review_video(video, manifest_file)
        self.assertTrue(report["passed"])
        self.assertEqual(report["probe"]["video"]["frames"], frames)
        self.assertEqual(report["audio_content"]["offset_ms"], 0.0)
        self.assertEqual(report["audio_content"]["captions_without_speech"], [])
        short = mux(Path(self.temp.name) / "short.mp4", frames - 3, narration)
        with self.assertRaisesRegex(RenderPreparationError, "decoded_frames_match_timeline"):
            verify_review_video(short, manifest_file)
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(verify_main(["--video", str(short), "--manifest", str(manifest_file)]), 1)
        # A valid AAC stereo stream that is silent must not pass merely because it exists.
        silent = mux(Path(self.temp.name) / "silent.mp4", frames)
        with self.assertRaisesRegex(RenderPreparationError, "narration_audible.*narration_content_matches"):
            verify_review_video(silent, manifest_file)
        # The prepared narration copy must still be the manifest's narration.
        original = narration.read_bytes()
        narration.write_bytes(original[:-2] + b"\x00\x01")
        with self.assertRaisesRegex(RenderPreparationError, "narration"):
            verify_review_video(video, manifest_file)
        narration.write_bytes(original)

        # IDE playback copy: bit-identical H.264, MP3 audio, content verified, never overwrites.
        copy_file = Path(self.temp.name) / "review-ide.mp4"
        review_bytes = video.read_bytes()
        copy_report = ide_review_copy(video, copy_file, manifest_file)
        self.assertTrue(copy_report["passed"])
        self.assertEqual(video.read_bytes(), review_bytes)
        self.assertEqual(video_stream_md5(copy_file), video_stream_md5(video))
        self.assertEqual(copy_report["probe"]["audio"]["codec"], "mp3")
        copy_bytes = copy_file.read_bytes()
        with self.assertRaisesRegex(RenderPreparationError, "new file"):
            ide_review_copy(video, copy_file, manifest_file)
        self.assertEqual(copy_file.read_bytes(), copy_bytes)
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(ide_copy_main(["--video", str(silent), "--manifest", str(manifest_file),
                                            "--output", str(Path(self.temp.name) / "silent-ide.mp4")]), 1)
        self.assertFalse((Path(self.temp.name) / "silent-ide.mp4").exists())


class AudioContentTests(unittest.TestCase):
    """A stream that exists is not enough: it must be this narration, audible, complete and in sync."""

    @classmethod
    def setUpClass(cls):
        from tempfile import TemporaryDirectory
        cls.temp = TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.frames = 150
        cls.narration = cls.root / "narration.wav"
        speech_like(cls.narration, cls.frames / 30)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def report(self, name, audio=None, audio_filter="anull", captions=()):
        video = mux(self.root / f"{name}.mp4", self.frames, audio, audio_filter)
        return audio_content_report(video, self.narration, captions=captions)

    def failing(self, report):
        return sorted(k for k, v in report["checks"].items() if not v)

    def test_matching_narration_passes(self):
        report = self.report("match", self.narration)
        self.assertEqual(self.failing(report), [])
        self.assertEqual(report["measures"]["offset_ms"], 0.0)
        self.assertGreaterEqual(report["measures"]["waveform_correlation"], 0.95)

    def test_silent_stream_fails(self):
        self.assertIn("narration_audible", self.failing(self.report("silent")))

    def test_inaudible_stream_fails(self):
        failing = self.failing(self.report("quiet", self.narration, "volume=-40dB"))
        self.assertIn("narration_audible", failing)
        self.assertIn("narration_level_preserved", failing)

    def test_different_audio_fails(self):
        other = self.root / "other.wav"
        speech_like(other, self.frames / 30, seed=99)
        self.assertIn("narration_content_matches", self.failing(self.report("other", other)))

    def test_shifted_audio_fails_synchronization(self):
        report = self.report("late", self.narration, "adelay=120:all=1")
        self.assertIn("narration_synchronized", self.failing(report))
        self.assertAlmostEqual(report["measures"]["offset_ms"], 120, delta=10)

    def test_truncated_audio_fails_completeness(self):
        self.assertIn("narration_complete", self.failing(self.report("cut", self.narration, "atrim=0:3")))

    def test_caption_over_silence_fails(self):
        captions = [{"caption_id": "c1", "start_seconds": 0.5, "end_seconds": 1.5},
                    {"caption_id": "c2", "start_seconds": 3.0, "end_seconds": 4.0}]
        self.assertEqual(self.failing(self.report("captions", self.narration, captions=captions)), [])
        report = self.report("gap", self.narration, "volume=enable='between(t,2.9,4.1)':volume=0", captions=captions)
        self.assertEqual(report["measures"]["captions_without_speech"], ["c2"])
        self.assertIn("captions_synchronized_with_speech", self.failing(report))

if __name__ == "__main__":
    unittest.main()
