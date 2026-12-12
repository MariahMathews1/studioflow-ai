"""Phase 3.2 StoryboardAgent: timing, coverage, identity, schema, providers, failures."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from scripts.demo_workflow import make_demo_workflow
from scripts.storyboard import main as storyboard_main
from studioflow_ai.models import VideoScript
from studioflow_ai.narration import FakeNarrationProvider, NarrationSettings, generate_narration, record_approval
from studioflow_ai.providers import (
    InvalidResponseError, MockAIProvider, ProviderTimeoutError, SpendingLedger,
)
from studioflow_ai.providers.openai_schema import structured_output_schema
from studioflow_ai.storage import WorkspaceRepository
from studioflow_ai.storyboard import (
    COMPONENTS, IMPLEMENTED_COMPONENTS, MIN_BEAT_FRAMES, Storyboard, StoryboardAgent,
    StoryboardDraft, StoryboardRequest, StoryboardTimingError, assemble_storyboard, scene_windows,
)
from studioflow_ai.storyboard.service import (
    StoryboardInputsError, demo_draft, load_inputs, production_directory,
)
from studioflow_ai.storyboard.timing import total_frames, words


FFPROBE = shutil.which("ffprobe")


class FakeAPIClient:
    """Responses-compatible client; no SDK credentials or network transport."""

    def __init__(self, content):
        self.content = content
        self.calls = []
        self.responses = self

    def with_options(self, **_):
        return self

    def create(self, **params):
        self.calls.append(params)
        return SimpleNamespace(
            model=params["model"], id="resp_fake_storyboard", status="completed", output=[],
            output_text=self.content, usage=SimpleNamespace(input_tokens=1000, output_tokens=500),
        )


@unittest.skipUnless(FFPROBE, "FFprobe is required to build measured narration fixtures")
class StoryboardTestCase(unittest.TestCase):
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
            repo.register_project(request.project_id, request.topic,
                                  content_category=request.content_category)
            repo.save_run(result)
            script = result.scriptwriting.script
            ids = {"workflow_id": result.workflow_id, "script_id": script.id, "revision": script.revision}
            record_approval(repo, self.data, approved_by="Owner", **ids)
            self.manifest, self.narration_dir, _ = generate_narration(
                repo, self.data, FakeNarrationProvider(), settings=NarrationSettings(), **ids)
            self.inputs = load_inputs(repo, self.data, narration_fingerprint=self.manifest.fingerprint, **ids)
        self.ids = ids
        self.script = self.inputs.script
        self.brief = self.inputs.run.result.research.brief

    def draft(self, scene_overrides=None):
        data = demo_draft(self.script).model_dump(mode="json")
        for index, override in (scene_overrides or {}).items():
            data["scenes"][index].update(override)
        return data

    def assemble(self, draft):
        return assemble_storyboard(StoryboardDraft.model_validate(draft), storyboard_id=self.inputs.request().storyboard_id,
                                   script=self.script, brief=self.brief, manifest=self.manifest,
                                   style=self.inputs.request().style)

    def run_agent(self, content):
        provider = MockAIProvider([content if isinstance(content, str) else json.dumps(content)])
        return StoryboardAgent(provider).run(self.inputs.request()), provider


class TimingTests(StoryboardTestCase):
    def test_scene_windows_tile_the_complete_measured_audio(self):
        windows = scene_windows(self.manifest)
        self.assertEqual(len(windows), len(self.script.segments))
        self.assertEqual(windows[0].start_frame, 0)
        for previous, current in zip(windows, windows[1:]):
            self.assertEqual(previous.end_frame, current.start_frame)
            # The pause after a segment belongs to that segment's scene.
            self.assertGreater(current.start_frame / 30, previous.narration_end)
        duration = self.manifest.timing.measured_duration_seconds
        self.assertEqual(windows[-1].end_frame, total_frames(duration))
        self.assertGreaterEqual(windows[-1].end_frame / 30, duration)

    def test_pilot_duration_rounds_up_to_cover_audio(self):
        self.assertEqual(total_frames(73.125), 2194)
        self.assertEqual(total_frames(73.0), 2190)

    def test_inconsistent_measured_pauses_are_rejected(self):
        segments = list(self.manifest.segments)
        segments[1] = segments[1].model_copy(update={"start_seconds": segments[1].start_seconds + 1})
        broken = self.manifest.model_copy(update={"segments": tuple(segments)})
        with self.assertRaises(StoryboardTimingError) as caught:
            scene_windows(broken)
        self.assertEqual(caught.exception.code, "narration_pauses_inconsistent")

    def test_beats_tile_scenes_and_follow_narration_cues(self):
        board = self.assemble(self.draft())
        self.assertEqual(board.total_frames, total_frames(self.manifest.timing.measured_duration_seconds))
        for scene, segment in zip(board.scenes, self.manifest.segments):
            self.assertEqual(scene.segment_id, segment.segment_id)
            self.assertEqual(scene.beats[0].start_frame, scene.start_frame)
            self.assertEqual(scene.beats[-1].end_frame, scene.end_frame)
            tokens = words(segment.narration_text)
            for beat in scene.beats[1:]:
                index = next(i for i in range(len(tokens)) if tokens[i:i + len(words(beat.narration_cue))]
                             == words(beat.narration_cue))
                expected = round((segment.start_seconds + segment.measured_duration_seconds * index
                                  / len(tokens)) * 30)
                self.assertEqual(beat.start_frame, expected)

    def test_rule_violations_have_fixed_codes(self):
        long_index = max(range(len(self.script.segments)),
                         key=lambda i: len(self.script.segments[i].narration_text.split()))
        segment = self.script.segments[long_index]
        tokens = segment.narration_text.split()
        base = self.draft()["scenes"][long_index]["beats"][0]
        other = self.script.segments[(long_index + 1) % len(self.script.segments)]
        cases = {
            "narration_cue_not_found_in_order": {long_index: {"beats": [base, {**base}]}},
            "beat_shorter_than_minimum": {long_index: {"beats": [
                {**base, "narration_cue": tokens[0]}, {**base, "narration_cue": " ".join(tokens[1:3])}]}},
            "scene_segment_order_mismatch": {long_index: {"segment_id": str(other.id)}},
            "beat_claim_not_cited_by_scene": {long_index: {"claim_ids": [], "beats": [
                {**base, "claim_ids": [str(self.brief.claims[0].id)]}]}},
        }
        for code, overrides in cases.items():
            # Fixture speech is exactly 12 frames per word; require one more for this case.
            with self.subTest(code=code), patch("studioflow_ai.storyboard.timing.MIN_BEAT_FRAMES", 13):
                with self.assertRaises(StoryboardTimingError) as caught:
                    self.assemble(self.draft(overrides))
                self.assertEqual(caught.exception.code, code)
        uncited = {claim.id for claim in self.brief.claims} - set(segment.claim_ids)
        if uncited:
            with self.assertRaises(StoryboardTimingError):
                self.assemble(self.draft({long_index: {"claim_ids": [str(next(iter(uncited)))]}}))
        draft = self.draft()
        draft["scenes"] = draft["scenes"][:-1]
        with self.assertRaises(StoryboardTimingError) as caught:
            self.assemble(draft)
        self.assertEqual(caught.exception.code, "scene_count_must_match_narration_segments")
        self.assertGreaterEqual(MIN_BEAT_FRAMES, 12)

    def test_storyboard_contract_rejects_gaps_overlaps_and_short_coverage(self):
        data = self.assemble(self.draft()).model_dump(mode="json")
        gap = json.loads(json.dumps(data))
        gap["scenes"][1]["start_frame"] += 1
        gap["scenes"][1]["beats"][0]["start_frame"] += 1
        short = {**json.loads(json.dumps(data)), "narration_duration_seconds": data["total_frames"] / 30 + 1}
        for broken in (gap, short):
            with self.assertRaises(ValidationError):
                Storyboard.model_validate(broken)


class SchemaTests(unittest.TestCase):
    def test_draft_schema_is_strict_structured_output_compatible(self):
        schema = structured_output_schema(StoryboardDraft.model_json_schema())
        text = json.dumps(schema)
        for forbidden in ("start_frame", "start_seconds", "end_frame"):
            self.assertNotIn(forbidden, text)  # The model never chooses times.

    def test_component_vocabulary_is_planned_not_implemented(self):
        self.assertEqual(len(COMPONENTS), 10)
        self.assertEqual(IMPLEMENTED_COMPONENTS, frozenset())
        self.assertTrue(all(spec.renderer_status == "planned" for spec in COMPONENTS.values()))


@unittest.skipUnless(FFPROBE, "FFprobe is required to build measured narration fixtures")
class DraftValidationTests(StoryboardTestCase):
    def test_draft_limits_text_and_vocabulary(self):
        beat = self.draft()["scenes"][0]["beats"][0]
        for change in ({"on_screen_text": ["a", "b", "c", "d"]}, {"on_screen_text": ["x" * 43]},
                       {"component": "stock_footage"}, {"asset_requirements": [{
                           "description": "logo", "kind": "icon", "origin": "third_party"}]}):
            data = self.draft()
            data["scenes"][0]["beats"] = [{**beat, **change}]
            with self.subTest(change=list(change)), self.assertRaises(ValidationError):
                StoryboardDraft.model_validate(data)


class IdentityTests(StoryboardTestCase):
    def test_request_requires_matching_script_snapshot_and_workflow(self):
        segments = list(self.script.segments)
        segments[0] = segments[0].model_copy(update={"narration_text": "Altered text."})
        altered = VideoScript.model_validate({**self.script.model_dump(), "segments": segments})
        with self.assertRaises(ValidationError):
            self.inputs.request().model_validate({**self.inputs.request().model_dump(), "script": altered})
        with self.assertRaises(ValidationError):
            StoryboardRequest.model_validate({**self.inputs.request().model_dump(),
                                              "workflow_id": self.script.id})

    def test_load_inputs_rejects_wrong_fingerprint_tampering_and_missing_approval(self):
        with WorkspaceRepository(self.workspace, create=False) as repo:
            with self.assertRaises(StoryboardInputsError):
                load_inputs(repo, self.data, narration_fingerprint="0" * 16, **self.ids)
            (self.narration_dir / "segments" / "01.wav").write_bytes(b"tampered")
            with self.assertRaises(StoryboardInputsError):
                load_inputs(repo, self.data, narration_fingerprint=self.manifest.fingerprint, **self.ids)

    def test_missing_approval_is_rejected(self):
        shutil.rmtree(self.data / "approvals")
        with WorkspaceRepository(self.workspace, create=False) as repo, self.assertRaises(StoryboardInputsError):
            load_inputs(repo, self.data, narration_fingerprint=self.manifest.fingerprint, **self.ids)


class AgentTests(StoryboardTestCase):
    def test_single_request_with_separate_instructions_and_no_times_requested(self):
        result, provider = self.run_agent(self.draft())
        (request,) = provider.requests
        self.assertEqual((request.task, request.max_output_tokens), ("storyboard", 8192))
        self.assertIn("storyboard worker", request.system_instructions)
        payload = json.loads(request.user_prompt)
        self.assertNotIn("storyboard worker", request.user_prompt)
        self.assertEqual([s["segment_id"] for s in payload["script_segments"]],
                         [str(s.id) for s in self.script.segments])
        board = result.storyboard
        self.assertEqual((board.workflow_id, board.script_id, board.script_revision, board.narration_fingerprint,
                          board.narration_sha256), (self.ids["workflow_id"], self.script.id, self.script.revision,
                                                    self.manifest.fingerprint, self.manifest.narration_sha256))
        self.assertTrue(result.is_simulated)
        self.assertIn("UNSUITABLE FOR PUBLICATION", result.notice)
        self.assertEqual((result.review_status, result.visual_fact_check_status, result.publication_status),
                         ("unreviewed", "not_fact_checked", "not_authorized"))
        self.assertEqual(set(result.component_renderer_status.values()), {"planned"})

    def test_invalid_outputs_raise_safe_errors(self):
        bad_cue = self.draft({0: {"beats": [{**self.draft()["scenes"][0]["beats"][0],
                                              "narration_cue": "words never spoken"}]}})
        for content in ("{not json", json.dumps({"title": "x"}), json.dumps(bad_cue)):
            with self.subTest(content=content[:20]), self.assertRaises(InvalidResponseError) as caught:
                self.run_agent(content)
            self.assertNotIn("never spoken", str(caught.exception))
        with self.assertRaises(ProviderTimeoutError):
            StoryboardAgent(MockAIProvider([ProviderTimeoutError()])).run(self.inputs.request())

    def test_unsupported_visible_text_is_flagged_for_review(self):
        draft = self.draft()
        draft["scenes"][0]["beats"][0]["on_screen_text"] = ["Ten times faster"]
        draft["scenes"][0]["beats"][0]["is_illustrative_example"] = True
        result, _ = self.run_agent(draft)
        kinds = {(flag.beat_id, flag.kind) for flag in result.review_flags}
        self.assertIn(("scene-01-beat-01", "text_not_in_narration_or_claims"), kinds)
        self.assertIn(("scene-01-beat-01", "illustrative_example"), kinds)


class CommandTests(StoryboardTestCase):
    def cli(self, *args, client=None):
        output = StringIO()
        identity = ["--workflow-id", str(self.ids["workflow_id"]), "--script-id", str(self.ids["script_id"]),
                    "--revision", str(self.ids["revision"]), "--narration-fingerprint", self.manifest.fingerprint]
        argv = ["--workspace", str(self.workspace), "--data-dir", str(self.data),
                "--ledger", str(self.data / "ledger.sqlite3"), *args[:1], *identity, *args[1:]]
        with redirect_stdout(output):
            code = storyboard_main(argv, client_factory=(lambda: client) if client else None)
        return code, json.loads(output.getvalue())

    def files(self):
        return sorted(str(p) for p in self.data.rglob("*") if p.is_file())

    def test_dry_run_reads_no_key_and_writes_nothing(self):
        before = self.files()
        with patch("studioflow_ai.providers.openai.sdk.OpenAI",
                   side_effect=AssertionError("no client")), patch.dict("os.environ", {}, clear=True):
            for command in ("plan", "generate"):
                code, payload = self.cli(command)
                self.assertEqual((code, payload["mode"], payload["planned_requests"]), (0, "dry_run", 1))
        self.assertEqual(self.files(), before)
        self.assertEqual(payload["scene_windows"][-1]["frames"][1],
                         total_frames(self.manifest.timing.measured_duration_seconds))

    def test_live_requires_explicit_provider(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            self.cli("generate", "--live")

    def test_live_generation_uses_ledger_once_and_saves_traceable_artifact(self):
        client = FakeAPIClient(demo_draft(self.script).model_dump_json())
        code, payload = self.cli("generate", "--provider", "openai", "--live", client=client)
        self.assertEqual(code, 0, payload)
        self.assertEqual(len(client.calls), 1)
        records = SpendingLedger(self.data / "ledger.sqlite3").records()
        self.assertEqual(len(records), 1)
        self.assertEqual(str(records[0].workflow_id), payload["execution_id"])
        self.assertEqual(records[0].state, "settled")
        saved = json.loads(Path(payload["storyboard_file"]).read_text())
        self.assertEqual(saved["execution_id"], payload["execution_id"])
        self.assertEqual(saved["provider"], "openai")
        self.assertIsNotNone(saved["spending_ledger_path"])
        execution = json.loads((Path(payload["storyboard_file"]).parent / "execution.json").read_text())
        self.assertEqual((execution["narration_fingerprint"], execution["automatic_retries"]),
                         (self.manifest.fingerprint, 0))
        # A second paid request needs explicit authorization.
        code, payload = self.cli("generate", "--provider", "openai", "--live", client=client)
        self.assertEqual((code, payload["error"]), (1, "StoryboardExistsError"))
        self.assertEqual(len(client.calls), 1)
        code, payload = self.cli("show")
        self.assertEqual(payload["executions"][0]["status"], "completed")
        self.assertEqual(payload["storyboard"]["total_frames"],
                         total_frames(self.manifest.timing.measured_duration_seconds))

    def test_live_invalid_output_records_failure_without_retry(self):
        client = FakeAPIClient("{not json")
        code, payload = self.cli("generate", "--provider", "openai", "--live", client=client)
        self.assertEqual((code, payload["error"]), (1, "InvalidResponseError"))
        self.assertEqual(len(client.calls), 1)
        failure = Path(payload["failure_file"])
        self.assertTrue(failure.is_file())
        self.assertFalse((failure.parent / "storyboard.json").exists())
        self.assertNotIn("not json", failure.read_text())
        self.assertEqual(len(payload["local_spending"]), 1)
        code, payload = self.cli("show")
        self.assertEqual(payload["executions"][0]["status"], "failed")

    def test_demo_saves_only_simulated_output_under_demos(self):
        code, payload = self.cli("demo")
        self.assertEqual(code, 0)
        path = Path(payload["storyboard_file"])
        self.assertIn(str(self.data / "demos" / "storyboards"), str(path))
        self.assertTrue(payload["is_simulated"])
        self.assertFalse(production_directory(self.data, self.manifest).exists())
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(storyboard_main(["show", "--file", str(path)]), 0)
        self.assertEqual(json.loads(output.getvalue())["execution_id"], payload["execution_id"])


if __name__ == "__main__":
    unittest.main()
