"""Phase 5.5D: generic production mastering and the publication package (local FFmpeg only)."""

from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import unittest

from scripts.production_package import main as package_main
from studioflow_ai.render import RenderPreparationError
from studioflow_ai.render.master import MasteringError, video_stream_md5
from studioflow_ai.render.production_master import MASTER_NAME, export_directory, master_production, preflight
from studioflow_ai.render.publication import PackageError, PublicationMetadata, build_publication_package
from studioflow_ai.visual.review_edit import accept_review_edit, approve_visuals
from tests import test_render_prepare
from tests import test_render_production, test_review_edit
from tests.test_render_production import mux, speech_like



def fake_spot(passed=True):
    def check(video, manifest_file, frames):
        return {"method": "fake-for-tests", "minimum_psnr_db": 30.0, "passed": passed,
                "frames": [{"frame": f, "psnr_db": 40.0 if passed else 10.0, "passed": passed} for f in frames]}
    return check


@unittest.skipUnless(test_render_prepare.FFPROBE, "FFmpeg/FFprobe are required")
class ProductionMasteringTests(unittest.TestCase):
    setUp_base = test_render_production.ProductionPreparationTests.setUp
    save_storyboard = test_render_production.ProductionPreparationTests.save_storyboard
    prepare = test_render_production.ProductionPreparationTests.prepare
    edit_file = test_review_edit.ReviewEditTests.edit_file
    op = staticmethod(test_review_edit.ReviewEditTests.op)
    valid = test_review_edit.ReviewEditTests.valid
    claim = test_review_edit.ReviewEditTests.claim
    ts = test_review_edit.TS_OK

    def setUp(self):
        self.setUp_base()
        self.root = Path(self.temp.name)
        out = accept_review_edit(self.result_file, self.valid(), ts_validator=self.ts)
        self.revision_result = Path(out["result_file"])
        self.manifest_file = Path(self.prepare(visual_result=self.revision_result)["manifest_file"])
        manifest = json.loads(self.manifest_file.read_text())
        narration = self.manifest_file.parent / "narration.wav"
        speech_like(narration, manifest["video"]["duration_in_frames"] / 30)
        manifest["audio"]["sha256"] = sha256(narration.read_bytes()).hexdigest()
        self.manifest_file.write_text(json.dumps(manifest), encoding="utf-8")
        self.manifest = manifest
        self.video = mux(self.root / "review.mp4", manifest["video"]["duration_in_frames"], narration)
        self.exports = self.root / "publication"

    def tearDown(self):
        self.temp.cleanup()

    def approve(self):
        approve_visuals(self.revision_result, "Channel owner", "Visuals approved")

    def master(self, **options):
        return master_production(self.video, self.manifest_file, self.revision_result, export_root=self.exports,
                                 spot_check=options.pop("spot_check", fake_spot()), **options)

    # ------------------------------------------------------------ preflight

    def test_mastering_requires_recorded_visual_approval(self):
        with self.assertRaisesRegex(RenderPreparationError, "visual approval"):
            self.master()
        self.assertFalse(self.exports.exists())

    def test_visual_result_must_be_the_one_the_manifest_was_prepared_from(self):
        self.approve()
        with self.assertRaisesRegex(RenderPreparationError, "not the one"):
            preflight(self.video, self.manifest_file, self.result_file)  # base assembly, not the revision
        self.assertFalse(self.exports.exists())

    def test_review_video_must_pass_audio_and_production_checks(self):
        self.approve()
        silent = mux(self.root / "silent.mp4", self.manifest["video"]["duration_in_frames"])
        with self.assertRaisesRegex(RenderPreparationError, "narration_audible"):
            master_production(silent, self.manifest_file, self.revision_result, export_root=self.exports, spot_check=fake_spot())
        self.assertFalse(self.exports.exists())

    def test_failed_spot_check_writes_nothing(self):
        self.approve()
        with self.assertRaisesRegex(MasteringError, "spot check"):
            self.master(spot_check=fake_spot(passed=False))
        self.assertFalse(export_directory(self.manifest, self.exports).exists())

    # ------------------------------------------------------------ master and package

    def metadata(self, **changes) -> Path:
        claim = self.claim()
        captions = [(c["start_frame"], c["end_frame"]) for c in self.manifest["captions"]["items"]]
        free = next(f for f in range(self.manifest["video"]["duration_in_frames"] - 1, -1, -1)
                    if not any(a <= f < b for a, b in captions))
        disclosure = "Narration is an AI-generated voice."
        data = {"metadata_schema": "studioflow.publication-metadata.v1", "project_id": self.manifest["identity"]["project_id"],
                "production_id": self.manifest["production"]["production_id"], "title": "A test production title",
                "description": f"A claim sentence for the test. {disclosure}", "hashtags": ["#Science", "#STEM", "#Test"],
                "ai_disclosure_line": disclosure, "copy_claims": [{"text": "A claim sentence for the test.", "claim_ids": [claim]}],
                "cover": {"frame": free, "reason": "Caption-free frame for tests."},
                "policy_review": {"reviewed_on": "2026-12-12", "reviewer": "test", "unresolved": [],
                                  "sources": [{"title": "Policy", "url": "https://example.org/policy", "status": "read",
                                               "finding": "Label realistic AI content."}]},
                "label_reviews": [{"subject": "Label", "verdict": "supported", "finding": "Matches the research.",
                                   "evidence": ["claim"]}],
                "prepared_by": "tests"}
        data.update(changes)
        path = self.root / f"metadata-{len(list(self.root.glob('metadata-*')))}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_masters_verifies_and_packages_without_authorising_publication(self):
        self.approve()
        review_bytes = self.video.read_bytes()
        report = self.master()
        out = export_directory(self.manifest, self.exports)
        self.assertEqual(report["status"], "mastered_verified", [k for k, v in report["verification"]["checks"].items() if not v])
        self.assertEqual(self.video.read_bytes(), review_bytes)
        self.assertEqual(video_stream_md5(out / MASTER_NAME), video_stream_md5(self.video))  # stream copy, no re-encode
        loud = report["loudness"]
        self.assertLessEqual(abs(loud["after_ebur128"]["integrated_lufs"] + 16), 1.0)
        self.assertLessEqual(loud["after_ebur128"]["true_peak_dbtp"], -2.0)
        self.assertLessEqual(loud["after_ebur128"]["loudness_range_lu"], 7.0)
        for check in ("review_video_unchanged", "decoded_frames_match_manifest", "audio_content:narration_content_matches"):
            self.assertTrue(report["verification"]["checks"][check], check)
        self.assertEqual(report["approvals"], {"visual": "approved", "mastering": "verified", "publication": "not_authorized"})
        self.assertTrue(all(report["visual"]["binding_checks"].values()))
        master_bytes = (out / MASTER_NAME).read_bytes()
        with self.assertRaisesRegex(MasteringError, "already exists"):
            self.master()
        self.assertEqual((out / MASTER_NAME).read_bytes(), master_bytes)

        # Invalid metadata or bindings are refused before anything is written.
        claim_ids = [self.claim()]
        bad = {"missing disclosure": {"description": "A claim sentence for the test. No disclosure here."},
               "copy not in description": {"copy_claims": [{"text": "Not in the copy at all.", "claim_ids": claim_ids}]},
               "unknown claim": {"copy_claims": [{"text": "A claim sentence for the test.",
                                                  "claim_ids": ["00000000-0000-4000-8000-000000000000"]}]},
               "duplicate hashtags": {"hashtags": ["#STEM", "#stem", "#Test"]},
               "other production": {"production_id": "00000000-0000-4000-8000-000000000001"},
               "cover outside video": {"cover": {"frame": 10 ** 6, "reason": "Out of range for tests."}},
               "cover under caption": {"cover": {"frame": self.manifest["captions"]["items"][0]["start_frame"],
                                                 "reason": "Captioned frame for tests."}}}
        before = sorted(p.name for p in out.iterdir())
        for name, change in bad.items():
            with self.subTest(name), self.assertRaises(PackageError):
                build_publication_package(out, self.metadata(**change))
            self.assertEqual(sorted(p.name for p in out.iterdir()), before)
        wrong_fc = self.root / "fact_check.json"
        wrong_fc.write_text(json.dumps({"outcome": "x", "has_blocking_findings": False, "human_approval": "not_approved",
                                        "report": {"scope": "s", "segment_reviews": [], "research_report": {
                                            "project_id": "other", "script_id": "other", "script_revision": 9, "findings": []}}}))
        with self.assertRaisesRegex(PackageError, "different script revision"):
            build_publication_package(out, self.metadata(fact_check_file=str(wrong_fc)))
        self.assertEqual(sorted(p.name for p in out.iterdir()), before)

        metadata = self.metadata()
        package = build_publication_package(out, metadata)
        self.assertEqual(package["publication"], {"status": "not_authorized", "authorized_by": None, "authorized_at": None,
                                                  "note": package["publication"]["note"]})
        gates = {g["gate"]: g["status"] for g in package["readiness"]["gates"]}
        for always in ("publication_authorization", "final_video_review", "ai_disclosure"):
            self.assertEqual(gates[always], "blocking")
        self.assertEqual((gates["visual_approval"], gates["mastering"], gates["narration_sync"], gates["platform_policy"]),
                         ("complete",) * 4)
        self.assertEqual(gates["script_publication_approval"], "blocking")  # fixture approval is development-only
        cover = PublicationMetadata.model_validate_json(metadata.read_text()).cover.frame
        for name, info in package["files"].items():
            self.assertEqual(sha256((out / name).read_bytes()).hexdigest(), info["sha256"], name)
        self.assertIn(f"cover-frame-{cover:04d}.png", package["files"])
        self.assertEqual((out / "production-manifest.json").read_bytes(), self.manifest_file.read_bytes())
        readiness = (out / "publication-readiness.md").read_text()
        self.assertIn("NOT AUTHORISED FOR PUBLICATION", readiness)
        self.assertIn("- [ ]", (out / "ai-disclosure-checklist.md").read_text())
        self.assertNotIn("- [x]", (out / "ai-disclosure-checklist.md").read_text())
        with self.assertRaisesRegex(PackageError, "already exist"):
            build_publication_package(out, metadata)

        # A changed master can no longer be packaged.
        (out / "publication-readiness.md").unlink()
        with open(out / MASTER_NAME, "ab") as handle:
            handle.write(b"\0")
        with self.assertRaisesRegex(PackageError, "changed since mastering"):
            build_publication_package(out, metadata)

    def test_command_line_exit_codes(self):
        args = ["master", "--review-video", str(self.video), "--manifest", str(self.manifest_file),
                "--visual-result", str(self.revision_result), "--export-root", str(self.exports)]
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(package_main(args, spot_check=fake_spot()), 1)  # no visual approval yet
        self.assertEqual(json.loads(out.getvalue())["error"], "RenderPreparationError")
        self.approve()
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(package_main(args, spot_check=fake_spot()), 0)
        printed = json.loads(out.getvalue())
        self.assertEqual((printed["status"], printed["approvals"]["publication"]), ("mastered_verified", "not_authorized"))
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(package_main(["package", "--export-dir", printed["export_directory"],
                                           "--metadata", str(self.metadata())]), 0)
        self.assertEqual(json.loads(out.getvalue())["publication"], "not_authorized")
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(package_main(["package", "--export-dir", printed["export_directory"],
                                           "--metadata", str(self.root / "missing.json")]), 1)


if __name__ == "__main__":
    unittest.main()
