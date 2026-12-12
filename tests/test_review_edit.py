"""Phase 5.5C: versioned offline review edits of completed visual compositions."""

from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import shutil
import unittest
from unittest import mock

from pydantic import ValidationError

from scripts.prepare_production import frames_main
from scripts.review_edit import main as review_main
from studioflow_ai.render import RenderPreparationError, prepare_production
from studioflow_ai.render.production import review_window
from studioflow_ai.visual import review_edit
from studioflow_ai.visual.review_edit import (ReviewEditError, VisualApproval, accept_review_edit, approve_visuals,
                                              inspect_revisions, plan_review_edit, verify_revision)
from studioflow_ai.visual.service import load_result
from tests.test_render_production import ProductionPreparationTests

TS_OK = staticmethod(lambda composition, outline: {"ok": True, "validator": "fake-for-tests", "codes": []})


def tree(root: Path) -> dict:
    return {str(p): sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*")) if p.is_file()}


class ReviewEditTests(unittest.TestCase):
    setUp = ProductionPreparationTests.setUp
    save_storyboard = ProductionPreparationTests.save_storyboard
    prepare = ProductionPreparationTests.prepare
    files = ProductionPreparationTests.files
    ts = TS_OK

    def tearDown(self):
        self.temp.cleanup()

    def edit_file(self, scenes, base=None, name="edit.json", **extra) -> Path:
        base = base or self.result_file
        payload = {"edit_schema": "studioflow.review-edit.v1", "base_result_sha256": sha256(Path(base).read_bytes()).hexdigest(),
                   "summary": "Review fixes for the test production.", "scenes": scenes, **extra}
        path = Path(self.temp.name) / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    @staticmethod
    def op(element_id, path, value, op="set"):
        return {"op": op, "element_id": element_id, "path": path, "value": value, "reason": "Owner review: adjust layout.",
                "issue": "TEST#1"}

    def valid(self, name="edit.json", base=None):
        return self.edit_file([{"scene_id": "scene-01", "operations": [
            self.op("s01_e01", "box.y", 620), self.op("s01_e01", "animations.0.easing", "out_cubic")]}], base=base, name=name)

    def operation_dir(self) -> Path:
        return self.result_file.parent.parent.parent.parent

    def claim(self) -> str:
        board = json.loads((self.result_file.parent / "request.json").read_text())["storyboard"]["storyboard"]
        return next(c for s in board["scenes"] if s["scene_id"] == "scene-02" for b in s["beats"] for c in b["claim_ids"])

    # ------------------------------------------------------------ dry run and acceptance

    def test_dry_run_validates_and_writes_nothing(self):
        edit = self.valid()
        before = tree(Path(self.temp.name))
        report, _ = plan_review_edit(self.result_file, edit, ts_validator=self.ts)
        self.assertEqual(report["status"], "validated")
        self.assertFalse(report["storage_writes"])
        self.assertEqual((report["provider_calls"], report["network_requests"], report["ledger_opened"]), (0, 0, False))
        self.assertEqual([(c["change"], c["element_id"], c["fields"]) for c in report["scenes"][0]["content_changes"]],
                         [("modified", "s01_e01", ["animations", "box"])])
        self.assertEqual(report["scenes"][0]["issues"], ["TEST#1"])
        self.assertEqual(report["unchanged_scene_ids"], ["scene-02", "scene-03"])
        self.assertTrue(report["unchanged_scenes_identical"])
        self.assertEqual(tree(Path(self.temp.name)), before)

    def test_accept_creates_an_append_only_revision_preserving_history(self):
        originals = tree(self.data)
        out = accept_review_edit(self.result_file, self.valid(), ts_validator=self.ts)
        self.assertTrue(out["accepted"])
        self.assertEqual(out["sequence"], 1)
        # Every earlier file (attempts, assemblies, exports) is byte-identical.
        self.assertTrue(all(tree(self.data).get(path) == digest for path, digest in originals.items()))
        revision_dir = Path(out["revision_directory"])
        self.assertEqual(revision_dir.parent.name, "review-revisions")
        self.assertEqual(revision_dir.name, f"0001-{out['revision_id']}")
        self.assertEqual((revision_dir / "edit-input.json").stat().st_mode & 0o777, 0o600)
        record, base = verify_revision(Path(out["result_file"]))
        self.assertEqual((record.base_kind, record.provider_calls, record.human_visual_review, record.publication_status),
                         ("scene_assembly", 0, "pending", "not_authorized"))
        self.assertEqual(record.base_result_sha256, sha256(self.result_file.read_bytes()).hexdigest())
        self.assertEqual([s.scene_id for s in record.scenes], ["scene-01"])
        self.assertEqual(base["chain"], [])
        # The assembly stays current and preparable; the scene store is unaware of revisions.
        rows = inspect_revisions(self.operation_dir())
        self.assertEqual([(r["sequence"], r["intact"], r["human_visual_review"]) for r in rows], [(1, True, "pending")])

    def test_identity_outline_and_unchanged_scenes_are_preserved(self):
        out = accept_review_edit(self.result_file, self.valid(), ts_validator=self.ts)
        old, new = load_result(self.result_file), load_result(Path(out["result_file"]))
        for field in ("identity", "title", "composition_id", "is_synthetic_test_data", "notice", "catalog_version"):
            self.assertEqual(getattr(new.composition, field), getattr(old.composition, field))
        self.assertEqual(new.outline, old.outline)
        self.assertEqual(new.composition.scenes[1:], old.composition.scenes[1:])
        self.assertNotEqual(new.composition.scenes[0], old.composition.scenes[0])
        self.assertEqual((new.execution_id, new.approval_id, new.storyboard_execution_id, new.project_id),
                         (old.execution_id, old.approval_id, old.storyboard_execution_id, old.project_id))

    def test_revisions_chain_and_preserve_claims_and_qualification_tags(self):
        claim = self.claim()
        first = accept_review_edit(self.result_file, self.edit_file([{"scene_id": "scene-02", "operations": [
            self.op("s02_e02", "claim_ids", [claim]), self.op("s02_e02", "illustrative_label", "Example")]}]),
            ts_validator=self.ts)
        second_base = Path(first["result_file"])
        second = accept_review_edit(second_base, self.valid(name="second.json", base=second_base), ts_validator=self.ts)
        record, base = verify_revision(Path(second["result_file"]))
        self.assertEqual((record.sequence, record.base_kind, str(record.base_revision_id)), (2, "review_revision", first["revision_id"]))
        self.assertEqual(base["chain"], [first["revision_id"]])
        for path, value, code in (("claim_ids", [], "claim_removed"), ("illustrative_label", None, "illustrative_label_removed")):
            report, _ = plan_review_edit(second_base, self.edit_file(
                [{"scene_id": "scene-02", "operations": [self.op("s02_e02", path, value)]}], base=second_base), ts_validator=self.ts)
            self.assertEqual(report["status"], "rejected")
            self.assertIn(code, [p["code"] for p in report["edit_problems"]])

    # ------------------------------------------------------------ invalid edits

    def test_invalid_edits_are_refused_before_validation(self):
        cases = [
            ([self.op("s01_e09", "box.y", 600)], "unknown_element"),
            ([self.op("s02_e01", "box.y", 600)], "foreign_element"),
            ([self.op("s01_e01", "element_id", "s01_e02")], "path_not_editable"),
            ([self.op("s01_e01", "box.depth", 3)], "unknown_path"),
            ([self.op("s01_e01", "animations.7.end", 0.5)], "unknown_path"),
            ([{**self.op("s01_e05", None, None, op="add_element"), "path": None,
               "value": {"element_id": "s01_e02"}}], "element_id_mismatch"),
        ]
        for operations, code in cases:
            with self.subTest(code=code), self.assertRaises(ReviewEditError) as caught:
                plan_review_edit(self.result_file, self.edit_file([{"scene_id": "scene-01", "operations": operations}]),
                                 ts_validator=self.ts)
            self.assertEqual(caught.exception.code, code)
        element = load_result(self.result_file).composition.scenes[0].elements[0].model_dump(mode="json")
        crowd = [{"op": "add_element", "element_id": f"s01_e{n:02d}", "value": {**element, "element_id": f"s01_e{n:02d}"},
                  "reason": "Owner review: stress element limit."} for n in range(2, 14)]
        with self.assertRaises(ReviewEditError) as caught:
            plan_review_edit(self.result_file, self.edit_file([{"scene_id": "scene-01", "operations": crowd}]), ts_validator=self.ts)
        self.assertEqual(caught.exception.code, "element_limit")

    def test_schema_base_and_no_op_errors(self):
        with self.assertRaises(ReviewEditError) as caught:  # every operation needs a reason
            plan_review_edit(self.result_file, self.edit_file([{"scene_id": "scene-01", "operations": [
                {"op": "set", "element_id": "s01_e01", "path": "box.y", "value": 620}]}]), ts_validator=self.ts)
        self.assertEqual(caught.exception.code, "invalid_edit_input")
        stale = self.valid()
        data = json.loads(stale.read_text()); data["base_result_sha256"] = "0" * 64; stale.write_text(json.dumps(data))
        with self.assertRaises(ReviewEditError) as caught:
            plan_review_edit(self.result_file, stale, ts_validator=self.ts)
        self.assertEqual(caught.exception.code, "base_mismatch")
        y = load_result(self.result_file).composition.scenes[0].elements[0].box.y
        report, _ = plan_review_edit(self.result_file, self.edit_file([{"scene_id": "scene-01", "operations": [
            self.op("s01_e01", "box.y", y)]}]), ts_validator=self.ts)
        self.assertIn("no_change", [p["code"] for p in report["edit_problems"]])

    def test_validator_failures_block_acceptance_and_write_nothing(self):
        before = tree(self.data)
        bad = self.edit_file([{"scene_id": "scene-01", "operations": [self.op("s01_e01", "box.x", -400)]}])
        out = accept_review_edit(self.result_file, bad, ts_validator=self.ts)
        self.assertFalse(out["accepted"])
        self.assertFalse(out["python_validation"]["ok"])
        self.assertIn("skipped", out["typescript_validation"])
        refused = accept_review_edit(self.result_file, self.valid(),
                                     ts_validator=lambda c, o: {"ok": False, "codes": ["text_does_not_fit"]})
        self.assertFalse(refused["accepted"])
        self.assertTrue(refused["python_validation"]["ok"])
        self.assertEqual(tree(self.data), before)
        self.assertFalse((self.operation_dir() / "review-revisions").exists())

    def test_recurring_object_elements_cannot_be_removed(self):
        with mock.patch.object(review_edit, "_bound_elements", return_value={"s02_e02"}):
            report, _ = plan_review_edit(self.result_file, self.edit_file([{"scene_id": "scene-02", "operations": [
                {"op": "remove_element", "element_id": "s02_e02", "reason": "Owner review: declutter."}]}]), ts_validator=self.ts)
        self.assertIn("bound_element_removed", [p["code"] for p in report["edit_problems"]])

    # ------------------------------------------------------------ integrity

    def test_tampering_with_a_revision_or_its_base_is_detected(self):
        out = accept_review_edit(self.result_file, self.valid(), ts_validator=self.ts)
        result_file, revision_dir = Path(out["result_file"]), Path(out["revision_directory"])
        for target in (revision_dir / "edit-input.json", result_file.parent / "composition.json", result_file):
            original = target.read_bytes()
            target.chmod(0o600)
            data = json.loads(original)
            if target.name == "edit-input.json":
                data["scenes"][0]["operations"][0]["value"] = 640
            elif target.name == "composition.json":
                data["scenes"][0]["elements"][0]["box"]["y"] = 640
            else:
                data["composition"]["scenes"][0]["elements"][0]["box"]["y"] = 640
            target.write_text(json.dumps(data))
            with self.subTest(target=target.name), self.assertRaises(ReviewEditError):
                verify_revision(result_file)
            target.write_bytes(original)
        verify_revision(result_file)
        # A revision whose base assembly was modified no longer loads.
        original = self.result_file.read_bytes()
        self.result_file.write_bytes(original.replace(b'"generated_at"', b'"generated_at" ', 1))
        with self.assertRaises(ReviewEditError):
            verify_revision(result_file)
        self.result_file.write_bytes(original)
        # Renumbered history is refused.
        renamed = revision_dir.with_name(f"0002-{out['revision_id']}")
        revision_dir.rename(renamed)
        with self.assertRaises(ReviewEditError):
            verify_revision(renamed / result_file.parent.name / "result.json")

    # ------------------------------------------------------------ production and approval

    def test_revision_prepares_a_new_production_and_approval_never_publishes(self):
        old = self.prepare()
        old_folder = Path(old["prepared_directory"])
        old_files = tree(old_folder)
        out = accept_review_edit(self.result_file, self.valid(), ts_validator=self.ts)
        revised = self.prepare(visual_result=Path(out["result_file"]))
        manifest = json.loads(Path(revised["manifest_file"]).read_text())
        self.assertEqual(manifest["production"]["kind"], "review_revision")
        self.assertEqual(manifest["production"]["production_id"], out["revision_id"])
        info = manifest["production"]["review_revision"]
        self.assertEqual((info["revision_chain"], info["edited_scene_ids"], info["human_visual_review"], info["publication_status"]),
                         ([out["revision_id"]], ["scene-01"], "pending", "not_authorized"))
        self.assertNotEqual(Path(revised["prepared_directory"]), old_folder)
        self.assertEqual(tree(old_folder), old_files)  # the historical production is untouched
        self.prepare()  # and the original assembly can still be prepared

        approval = approve_visuals(Path(out["result_file"]), "Channel owner", "Visuals approved")
        self.assertEqual((approval["scope"], approval["publication_status"]), ("visual_only", "not_authorized"))
        with self.assertRaises(ReviewEditError):
            approve_visuals(Path(out["result_file"]), "Channel owner")
        again = self.prepare(visual_result=Path(out["result_file"]))
        info = json.loads(Path(again["manifest_file"]).read_text())["production"]["review_revision"]
        self.assertEqual((info["human_visual_review"], info["publication_status"]), ("approved", "not_authorized"))
        self.assertEqual(json.loads(Path(again["manifest_file"]).read_text())["production"]["human_review_status"], "pending")
        # No field or file can turn visual approval into publication authority.
        with self.assertRaises(ValidationError):
            VisualApproval.model_validate({**approval, "publication_status": "authorized"})
        approval_file = Path(out["revision_directory"]) / "visual-approval.json"
        approval_file.write_text(json.dumps({**json.loads(approval_file.read_text()), "composition_sha256": "1" * 64}))
        with self.assertRaises(RenderPreparationError):
            self.prepare(visual_result=Path(out["result_file"]))

    def test_tampered_revision_cannot_be_prepared(self):
        out = accept_review_edit(self.result_file, self.valid(), ts_validator=self.ts)
        edit = Path(out["revision_directory"]) / "edit-input.json"
        edit.chmod(0o600)
        edit.write_text(edit.read_text().replace("620", "630"))
        with self.assertRaises(RenderPreparationError):
            self.prepare(visual_result=Path(out["result_file"]))

    # ------------------------------------------------------------ frame-range review and CLI

    def test_review_windows_follow_storyboard_timing(self):
        manifest = Path(self.prepare()["manifest_file"])
        board = json.loads(manifest.read_text())["visual"]["outline"]["scenes"]
        window = review_window(manifest, ["scene-02"])
        first = sum(b["duration_frames"] for b in board[0]["beats"])
        self.assertEqual(window["start_frame"], first)
        self.assertEqual(window["end_frame"], first + sum(b["duration_frames"] for b in board[1]["beats"]) - 1)
        self.assertIn(f"--frames={window['start_frame']}-{window['end_frame']}", window["render_command"])
        self.assertTrue(all(window["start_frame"] <= f <= window["end_frame"] for b in window["beats"] for f in b["representative_frames"]))
        explicit = review_window(manifest, frames=(3, 5))
        self.assertEqual((explicit["start_frame"], explicit["end_frame"]), (3, 5))
        for bad in ({"scene_ids": ["scene-99"]}, {"frames": (5, 3)}, {}):
            with self.subTest(bad=bad), self.assertRaises(RenderPreparationError):
                review_window(manifest, **bad)
        with redirect_stdout(StringIO()):
            self.assertEqual(frames_main(["--manifest", str(manifest), "--scene", "scene-01"]), 0)
            self.assertEqual(frames_main(["--manifest", str(manifest), "--scene", "scene-99"]), 1)
        output = Path(self.temp.name) / "exists.mp4"
        output.write_bytes(b"x")
        with redirect_stdout(StringIO()):
            self.assertEqual(frames_main(["--manifest", str(manifest), "--scene", "scene-01", "--render", str(output)]), 1)
        self.assertEqual(output.read_bytes(), b"x")

    def test_command_line(self):
        edit = self.valid()
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(review_main(["plan", "--base-result", str(self.result_file), "--edits", str(edit)], ts_validator=self.ts), 0)
        self.assertEqual(json.loads(out.getvalue())["status"], "validated")
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(review_main(["accept", "--base-result", str(self.result_file), "--edits", str(edit)], ts_validator=self.ts), 0)
        result_file = json.loads(out.getvalue())["result_file"]
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(review_main(["inspect", "--operation-dir", str(self.operation_dir())]), 0)
        self.assertEqual(len(json.loads(out.getvalue())), 1)
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(review_main(["approve", "--revision-result", result_file, "--approved-by", "Owner"]), 0)
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(review_main(["accept", "--base-result", str(self.result_file), "--edits",
                                          str(self.edit_file([{"scene_id": "scene-01", "operations": [self.op("s01_e01", "box.x", -400)]}]))],
                                         ts_validator=self.ts), 1)
        self.assertFalse(json.loads(out.getvalue())["accepted"])


@unittest.skipUnless(shutil.which("npx") and Path("renderer/node_modules/.bin/vitest").exists(),
                     "Node 22 renderer tooling is required for the real TypeScript validator")
class TypeScriptValidatorTests(unittest.TestCase):
    """The real renderer validator agrees with Python on the shared demo corpus."""

    def test_renderer_validator_reports_ok_and_issues(self):
        import subprocess
        version = subprocess.run(["node", "--version"], capture_output=True, text=True).stdout.strip()
        if not version.startswith("v22"):
            self.skipTest("Node 22 is required")
        corpus = json.loads(Path("contracts/visual/fixtures/scene-repair-cases.json").read_text())
        for case in (corpus["cases"][0], corpus["cases"][-1]):
            report = review_edit.run_typescript_validation(case["composition"], corpus["outline"])
            with self.subTest(case=case["name"]):
                self.assertEqual(sorted(report["codes"]), sorted(case["expect"]))
                self.assertEqual(report["ok"], not case["expect"])
        good = review_edit.run_typescript_validation(corpus["cases"][-1]["composition"], corpus["outline"])
        self.assertTrue(good["ok"], good)
        bad = review_edit.run_typescript_validation(corpus["cases"][0]["composition"], corpus["outline"])
        self.assertFalse(bad["ok"])
        self.assertTrue(bad["codes"])


if __name__ == "__main__":
    unittest.main()
