"""Phase 5.6B.1 visual quality diagnostics: synthetic fixtures establish expected behaviour."""

from copy import deepcopy
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib

from scripts.review_diagnostics import main as diagnostics_main
from studioflow_ai.render import frame_analysis as fa
from studioflow_ai.render.contact_sheet import ContactSheetError, build_contact_sheet, sample_frames
from studioflow_ai.render.motion_diagnostics import MotionDiagnosticsError, analyse_video
from studioflow_ai.render.production import PRODUCTION_SCHEMA
from studioflow_ai.render.quality_report import QualityReportError, build_quality_report
from studioflow_ai.visual.collisions import collision_findings, likely_text_collisions, presence, beat_windows
from studioflow_ai.visual.contracts import StoryboardOutline, VisualComposition
from studioflow_ai.visual.motion_checks import composition_motion_findings
from studioflow_ai.visual.warnings import COMPUTED_CODES, WarningCode

FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")
IDENTITY = {"storyboard_id": "00000000-0000-4000-8000-000000000056", "script_id": "00000000-0000-4000-9000-000000000056",
            "script_sha256": "5" * 64, "narration_fingerprint": "5" * 16, "narration_sha256": "6" * 64}
BEAT = 60  # frames per beat


def step(operation, start, end, beat="scene-01-beat-01", **extra):
    return {"operation": operation, "beat_id": beat, "start": start, "end": end, **extra}


def text(element_id, layer, steps, y=800, text_value="Signal travels", height=200):
    return {"element_id": element_id, "layer": layer, "box": {"x": 72, "y": y, "width": 936, "height": height},
            "component": {"type": "animated_text", "text": text_value}, "animations": steps}


def panel(element_id, layer, steps, box=(72, 600, 936, 600), parts=None, label=None):
    element = {"element_id": element_id, "layer": layer,
               "box": dict(zip(("x", "y", "width", "height"), box)),
               "component": {"type": "technical_diagram", "parts": list(parts) if parts is not None else [
                   {"part_id": "anchor", "kind": "node",
                    "rect": {"x": 0.05, "y": 0.05, "width": 0.1, "height": 0.1}}], "connections": [], "callouts": []},
               "animations": steps}
    if label:
        element["illustrative_label"] = label
    return element


def marker(element_id, layer, path, steps):
    return {"element_id": element_id, "layer": layer, "box": {"x": 72, "y": 400, "width": 936, "height": 800},
            "component": {"type": "moving_object", "path": [{"x": x, "y": y} for x, y in path]}, "animations": steps}


def fixture(*scenes, beats_per_scene=1):
    """Composition and outline: one list of elements per scene, BEAT frames per beat."""
    scenes = deepcopy(scenes)
    for n, elements in enumerate(scenes, start=1):
        for element in elements:
            for animation in element["animations"]:
                animation["beat_id"] = f"scene-{n:02d}-beat-{animation["beat_id"].rsplit("-", 1)[1]}"
    components = {"animated_text": "animated_text", "technical_diagram": "technical_diagram"}
    outline = {"identity": IDENTITY, "scenes": [
        {"scene_id": f"scene-{n:02d}", "claim_ids": [], "beats": [
            {"beat_id": f"scene-{n:02d}-beat-{b:02d}",
             "component": components.get(elements[0]["component"]["type"], elements[0]["component"]["type"]),
             "is_illustrative_example": False, "claim_ids": [], "duration_frames": BEAT}
            for b in range(1, beats_per_scene + 1)]} for n, elements in enumerate(scenes, start=1)]}
    composition = {"composition_schema": "studioflow.visual-composition.v1", "catalog_version": "1.0",
                   "composition_id": "quality-fixture", "title": "Quality fixture", "identity": IDENTITY,
                   "is_synthetic_test_data": True, "notice": "SYNTHETIC TEST DATA",
                   "scenes": [{"scene_id": f"scene-{n:02d}", "elements": elements}
                              for n, elements in enumerate(scenes, start=1)]}
    return VisualComposition.model_validate(composition), StoryboardOutline.model_validate(outline)


def codes(findings):
    return sorted(f["code"] for f in findings)


def manifest_for(composition, outline, captions=()):
    scenes, frame = [], 0
    for scene in outline.scenes:
        start = frame
        beats = []
        for beat in scene.beats:
            beats.append({"beat_id": beat.beat_id, "start_frame": frame, "end_frame": frame + beat.duration_frames})
            frame += beat.duration_frames
        scenes.append({"scene_id": scene.scene_id, "start_frame": start, "end_frame": frame, "beats": beats})
    return {"schema": PRODUCTION_SCHEMA, "identity": {"project_id": "00000000-0000-4000-a000-000000000056"},
            "production": {"production_id": "00000000-0000-4000-b000-000000000056"},
            "video": {"fps": 30, "duration_in_frames": frame, "width": 1080, "height": 1920},
            "scenes": scenes, "captions": {"items": list(captions)},
            "visual": {"composition": composition.model_dump(mode="json"), "outline": outline.model_dump(mode="json")}}


class CollisionTests(unittest.TestCase):
    def test_presence_follows_animation_windows_not_whole_beats(self):
        composition, outline = fixture([text("a", 1, [step("enter", 0.1, 0.3), step("exit", 0.5, 0.6)])])
        pres = presence(composition.scenes[0].elements[0], beat_windows(outline)["scene-01"])
        self.assertEqual((pres.start, pres.settled, pres.leaving, pres.end), (6, 18, 30, 36))

    def test_exit_before_entrance_is_not_a_collision(self):  # LiDAR Scene 04 beat 02 false positive
        composition, outline = fixture([text("a", 1, [step("enter", 0.0, 0.05), step("exit", 0.05, 0.25)]),
                                        text("b", 2, [step("enter", 0.30, 0.5)])])
        self.assertEqual(collision_findings(composition, outline), [])

    def test_crossfade_is_an_informational_transition_overlap(self):  # LiDAR Scene 05 beat 02
        composition, outline = fixture([text("a", 1, [step("enter", 0.0, 0.3), step("exit", 0.0, 0.12, "scene-01-beat-02")]),
                                        text("b", 2, [step("enter", 0.08, 0.32, "scene-01-beat-02")])], beats_per_scene=2)
        findings = collision_findings(composition, outline)
        self.assertEqual(codes(findings), ["transition_overlap"])
        self.assertEqual(findings[0]["severity"], "info")
        self.assertEqual(likely_text_collisions(composition, outline), [])

    def test_settled_text_on_text_is_a_likely_collision(self):
        composition, outline = fixture([text("a", 1, [step("enter", 0.0, 0.2)]), text("b", 2, [step("enter", 0.3, 0.5)])])
        findings = likely_text_collisions(composition, outline)
        self.assertEqual(codes(findings), ["text_overlap"])
        self.assertEqual((findings[0]["severity"], findings[0]["confidence"]), ("high", "likely"))
        self.assertEqual(findings[0]["element_ids"], ["a", "b"])
        self.assertEqual(findings[0]["scene_frames"][0], 30)  # both settled after b finishes entering
        self.assertTrue(findings[0]["suggestion"])

    def test_text_on_top_of_a_panel_is_an_intentional_overlay(self):  # LiDAR Scene 02 beat 02 false positive
        composition, outline = fixture([panel("p", 1, [step("enter", 0.0, 0.2)]),
                                        text("t", 2, [step("enter", 0.3, 0.5)])])
        findings = collision_findings(composition, outline)
        self.assertEqual(codes(findings), ["intentional_overlay"])
        self.assertEqual(likely_text_collisions(composition, outline), [])

    def test_text_behind_a_panel_is_occluded(self):
        composition, outline = fixture([text("t", 1, [step("enter", 0.0, 0.2)]),
                                        panel("p", 2, [step("enter", 0.3, 0.5)])])
        findings = likely_text_collisions(composition, outline)
        self.assertEqual(codes(findings), ["text_occluded"])
        self.assertEqual(findings[0]["severity"], "medium")

    def test_text_straddling_a_panel_edge_is_low_and_advisory(self):  # 5.5B review issue 5
        composition, outline = fixture([panel("p", 1, [step("enter", 0.0, 0.2)], box=(72, 600, 936, 300)),
                                        text("t", 2, [step("enter", 0.3, 0.5)], y=780)])
        findings = collision_findings(composition, outline)
        self.assertEqual(codes(findings), ["text_straddles_panel"])
        self.assertEqual(findings[0]["severity"], "low")
        self.assertEqual(likely_text_collisions(composition, outline), [])

    def test_illustrative_tag_over_its_own_part_and_label(self):  # 5.5B review issue 2
        node = {"part_id": "mirror", "kind": "node", "label": "Mirror 2",
                "rect": {"x": 0.62, "y": 0.0, "width": 0.36, "height": 0.2}}
        composition, outline = fixture([panel("p", 1, [step("enter", 0.0, 0.2)], parts=[node], label="Conceptual schematic")])
        found = codes(collision_findings(composition, outline))
        self.assertEqual(found, ["tag_covers_content", "text_overlap"])
        node["rect"] = {"x": 0.05, "y": 0.6, "width": 0.36, "height": 0.2}
        composition, outline = fixture([panel("p", 1, [step("enter", 0.0, 0.2)], parts=[node], label="Conceptual schematic")])
        self.assertEqual(collision_findings(composition, outline), [])

    def test_a_stroke_painted_over_text_is_flagged_only_when_in_front(self):  # 5.5B review issue 1
        path = [(0.0, 0.75), (1.0, 0.75)]  # y = 400 + 0.75 * 800 = 1000: through the centred text
        in_front = fixture([text("t", 1, [step("enter", 0.0, 0.2)], y=900),
                            marker("m", 2, path, [step("enter", 0.3, 0.4), step("move_along_path", 0.4, 0.9)])])
        findings = collision_findings(*in_front)
        self.assertEqual(codes(findings), ["mark_crosses_text"])
        self.assertEqual((findings[0]["severity"], findings[0]["confidence"]), ("low", "uncertain"))
        behind = fixture([marker("m", 1, path, [step("enter", 0.0, 0.1), step("move_along_path", 0.1, 0.9)]),
                          text("t", 2, [step("enter", 0.3, 0.5)], y=900)])
        self.assertEqual(collision_findings(*behind), [])


class CompositionMotionTests(unittest.TestCase):
    def test_entrance_or_exit_shorter_than_three_frames_is_abrupt(self):
        composition, outline = fixture([text("a", 1, [step("enter", 0.0, 0.02), step("exit", 0.8, 0.82)])])
        findings = composition_motion_findings(composition, outline)
        self.assertEqual(codes(findings), ["abrupt_fade", "abrupt_fade"])
        composition, outline = fixture([text("a", 1, [step("enter", 0.0, 0.1), step("exit", 0.8, 0.9)])])
        self.assertEqual(composition_motion_findings(composition, outline), [])

    def test_marker_relay_is_a_handover_not_a_defect(self):  # LiDAR Scene 03 reflected pulse
        relay = fixture([marker("m1", 1, [(0.1, 0.5), (0.5, 0.5)],
                                [step("enter", 0.0, 0.1), step("move_along_path", 0.1, 0.5), step("exit", 0.5, 0.52)]),
                         marker("m2", 2, [(0.52, 0.5), (0.1, 0.5)], [step("move_along_path", 0.52, 0.9)])])
        self.assertEqual(codes(composition_motion_findings(*relay)), ["marker_handover"])
        apart = fixture([marker("m1", 1, [(0.1, 0.5), (0.5, 0.5)],
                                [step("enter", 0.0, 0.1), step("move_along_path", 0.1, 0.5), step("exit", 0.5, 0.52)]),
                         marker("m2", 2, [(0.9, 0.1), (0.1, 0.1)], [step("move_along_path", 0.52, 0.9)])])
        self.assertEqual(codes(composition_motion_findings(*apart)), ["abrupt_appearance", "abrupt_fade"])

    def test_creative_warning_carry_codes_cover_everything_but_continuity(self):
        self.assertEqual(set(WarningCode.__args__) - COMPUTED_CODES,
                         {"visual_continuity_inconsistency", "stale_continuity_context"})


def still(value=20):
    return bytearray([value]) * (fa.W * fa.H)


def paint(frame, x, y, w, h, value=230):
    for yy in range(y, y + h):
        frame[yy * fa.W + x: yy * fa.W + x + w] = bytes([value]) * w
    return frame


class RenderedMotionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.composition, self.outline = fixture([text("a", 1, [step("enter", 0.0, 0.1)], y=300, height=600)],
                                                 [text("b", 1, [step("enter", 0.0, 0.1)], y=300, height=600)])
        self.manifest = Path(self.temp.name) / "production-manifest.json"
        self.manifest.write_text(json.dumps(manifest_for(self.composition, self.outline)), encoding="utf-8")

    def analyse(self, frames):
        return analyse_video(Path("unused.mp4"), self.manifest, frames=[bytes(f) for f in frames])

    def test_scene_cut_is_intentional(self):
        frames = [still(20) for _ in range(60)] + [still(90) for _ in range(60)]
        result = self.analyse(frames)
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["expected_events"], {"intentional_cut": 1})

    def test_pop_in_inside_a_still_beat_is_an_abrupt_change(self):
        frames = [still() for _ in range(120)]
        for f in frames[30:60]:
            paint(f, 9, 24, 18, 12)
        found = self.analyse(frames)["findings"]
        self.assertEqual(codes(found), ["abrupt_change"])
        self.assertEqual((found[0]["frames"], found[0]["element_ids"]), ([29, 30], ["a"]))

    def test_jump_during_smooth_motion_is_a_position_jump(self):
        frames, x = [], 0
        for i in range(120):
            x += 12 if i == 35 else 1 if 10 <= i < 45 else 0
            frames.append(paint(still(), x, 24, 6, 12))
        found = self.analyse(frames)["findings"]
        self.assertEqual(codes(found), ["position_jump"])
        self.assertEqual(found[0]["frames"], [34, 35])

    def test_rapid_flashing_is_flagged_and_slow_change_is_not(self):
        frames = [still(20 if (i // 2) % 2 else 240) if 10 <= i < 40 else still(20) for i in range(120)]
        found = [f for f in self.analyse(frames)["findings"] if f["code"] == "potential_flashing"]
        self.assertTrue(found)
        self.assertEqual({f["severity"] for f in found}, {"high"})
        slow = [still(20 if (i // 20) % 2 else 240) for i in range(120)]
        self.assertFalse([f for f in self.analyse(slow)["findings"] if f["code"] == "potential_flashing"])

    def test_caption_band_changes_at_caption_boundaries_are_expected(self):
        manifest = manifest_for(self.composition, self.outline, captions=[
            {"start_frame": 20, "end_frame": 50, "words": [{"start_seconds": 20 / 30}]}])
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")
        frames = [still() for _ in range(120)]
        for f in frames[20:50]:
            paint(f, 6, 68, 40, 8)
        result = self.analyse(frames)
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["expected_events"], {"caption_change": 2})

    def test_unexpected_caption_band_change_inside_scene_is_flagged(self):
        frames = [still() for _ in range(120)]
        for frame in frames[20:50]:
            paint(frame, 6, 68, 40, 8)
        found = self.analyse(frames)["findings"]
        self.assertEqual(codes(found), ["caption_discontinuity", "caption_discontinuity"])

    def test_frame_count_must_match_the_manifest(self):
        with self.assertRaises(MotionDiagnosticsError):
            self.analyse([still() for _ in range(100)])


def png_size(data: bytes) -> tuple[int, int]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    length, kind = struct.unpack(">I4s", data[8:16])
    assert kind == b"IHDR" and struct.unpack(">I", data[16 + length:20 + length])[0] == zlib.crc32(data[12:16 + length])
    return struct.unpack(">II", data[16:24])


@unittest.skipUnless(FFMPEG, "FFmpeg and FFprobe are required")
class ContactSheetAndReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        root = Path(cls.temp.name)
        cls.composition, cls.outline = fixture([text("a", 1, [step("enter", 0.0, 0.2)]), text("b", 2, [step("enter", 0.3, 0.5)])],
                                               [panel("p", 1, [step("enter", 0.0, 0.2)])], beats_per_scene=2)
        cls.manifest = root / "production-manifest.json"
        cls.manifest.write_text(json.dumps(manifest_for(cls.composition, cls.outline)), encoding="utf-8")
        cls.video, cls.short = root / "film.mp4", root / "short.mp4"
        for path, frames in ((cls.video, 240), (cls.short, 200)):
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30", "-frames:v", str(frames),
                            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def out(self, name):
        return Path(self.temp.name) / name

    def test_sampling_density_and_identity(self):
        manifest = json.loads(self.manifest.read_text("utf-8"))
        tiles = sample_frames(manifest, per_beat=2)
        self.assertEqual([t["frame"] for t in tiles], [15, 45, 75, 105, 135, 165, 195, 225])
        self.assertEqual(tiles[4]["scene_id"], "scene-02")
        self.assertEqual(tiles[4]["beat_id"], "scene-02-beat-01")
        self.assertEqual(tiles[1]["timestamp_s"], 1.5)
        every = sample_frames(manifest, every=100)
        self.assertEqual([t["frame"] for t in every], [0, 100, 120, 200])
        self.assertEqual([t["scene_start"] for t in every], [True, False, True, False])
        for bad in ({"per_beat": 0}, {"every": 0}):
            with self.assertRaises(ContactSheetError):
                sample_frames(manifest, **bad)

    def test_contact_sheet_pages_index_and_refusals(self):
        before = (self.video.read_bytes(), self.manifest.read_bytes())
        output = self.out("sheet")
        index = build_contact_sheet(self.video, self.manifest, output, per_beat=3, columns=4, rows_per_page=2)
        self.assertEqual(index["schema"], "studioflow.contact-sheet.v1")
        self.assertEqual(index["pages"], ["contact-sheet-01.png", "contact-sheet-02.png"])
        self.assertEqual(len(index["tiles"]), 12)
        self.assertEqual({(t["page"], t["row"], t["column"]) for t in index["tiles"][:8]},
                         {(1, r, c) for r in range(2) for c in range(4)})
        self.assertEqual(json.loads((output / "index.json").read_text("utf-8"))["tiles"], index["tiles"])
        for page_number, page in enumerate(index["pages"], start=1):
            width, height = png_size((output / page).read_bytes())
            self.assertGreater(width, 4 * 216)
            tile_rows = 1 + max(t["row"] for t in index["tiles"] if t["page"] == page_number)
            self.assertGreater(height, tile_rows * 384)
        with self.assertRaises(ContactSheetError):
            build_contact_sheet(self.video, self.manifest, output)
        with self.assertRaises(ContactSheetError):
            build_contact_sheet(self.short, self.manifest, self.out("short-sheet"))
        self.assertFalse(self.out("short-sheet").exists())
        self.assertEqual((self.video.read_bytes(), self.manifest.read_bytes()), before)

    def test_quality_report_consolidates_and_never_overwrites(self):
        output = self.out("report")
        report = build_quality_report(self.manifest, output, video=self.video, contact_sheet_per_beat=1)
        self.assertEqual(report["schema"], "studioflow.quality-report.v1")
        self.assertIn("thresholds", report["creative_diagnostics"])
        self.assertEqual(report["findings"][0]["timestamp_seconds"], [1.0, 4.0])
        first = report["findings"][0]
        self.assertEqual((first["id"], first["code"], first["severity"]), ("Q001", "text_overlap", "high"))
        self.assertEqual((first["scene_id"], first["element_ids"], first["beat_ids"]), ("scene-01", ["a", "b"], ["scene-01-beat-01", "scene-01-beat-02"]))
        self.assertEqual(first["frames"], [30, 120])
        self.assertEqual(report["contact_sheet"]["tiles"], 4)
        self.assertTrue((output / "contact-sheet" / "index.json").is_file())
        self.assertIn("| Q001 | high | likely | text_overlap |", (output / "quality-report.md").read_text("utf-8"))
        self.assertEqual(json.loads((output / "quality-report.json").read_text("utf-8"))["findings"], report["findings"])
        with self.assertRaises(QualityReportError):
            build_quality_report(self.manifest, output)
        with self.assertRaises(QualityReportError):
            build_quality_report(self.manifest, self.out("no-video"), contact_sheet_per_beat=1)
        self.assertFalse(self.out("no-video").exists())

    def test_command_exit_codes(self):
        def run(*args):
            with redirect_stdout(StringIO()) as out:
                code = diagnostics_main(list(args))
            return code, json.loads(out.getvalue())

        code, body = run("report", "--manifest", str(self.manifest), "--output-dir", str(self.out("cli-report")))
        self.assertEqual((code, body["summary"]["actionable"]), (0, 3))
        self.assertEqual(run("report", "--manifest", str(self.manifest), "--output-dir", str(self.out("cli-report")))[0], 1)
        code, body = run("contact-sheet", "--video", str(self.video), "--manifest", str(self.manifest), "--every", "60",
                         "--output-dir", str(self.out("cli-sheet")))
        self.assertEqual((code, body["tiles"]), (0, 4))
        bad = self.out("not-a-manifest.json")
        bad.write_text("{}", encoding="utf-8")
        self.assertEqual(run("report", "--manifest", str(bad), "--output-dir", str(self.out("cli-bad")))[0], 1)


if __name__ == "__main__":
    unittest.main()
