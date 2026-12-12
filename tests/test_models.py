"""Contract validation tests using fictional, explicitly marked pilot data."""

from copy import deepcopy
import json
from pathlib import Path
import unittest
from uuid import UUID, uuid4

from pydantic import ValidationError

from studioflow_ai.models import (
    FactCheckFinding,
    FactCheckReport,
    FactCheckReportStatus,
    FactCheckStatus,
    ResearchBrief,
    ResearchClaim,
    ScriptApproval,
    ScriptSegment,
    Source,
    VideoProject,
    VideoScript,
)


FIXTURE = Path(__file__).parent / "fixtures" / "synthetic_pilot.json"
UNKNOWN_ID = "ffffffff-ffff-4fff-8fff-ffffffffffff"


class ContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = json.loads(FIXTURE.read_text())

    def samples(self):
        brief = self.data["research_briefs"][0]
        script = self.data["scripts"][0]
        report = self.data["fact_check_reports"][0]
        return [
            (VideoProject, self.data, "topic"),
            (Source, brief["sources"][0], "retrieval_date"),
            (ResearchClaim, brief["claims"][0], "source_ids"),
            (ResearchBrief, brief, "project_id"),
            (ScriptSegment, script["segments"][0], "narration_text"),
            (VideoScript, script, "research_brief_id"),
            (FactCheckFinding, report["findings"][0], "status"),
            (FactCheckReport, report, "script_revision"),
            (ScriptApproval, self.data["script_approvals"][0], "approved_by"),
        ]

    def test_valid_construction_of_all_nine_models(self) -> None:
        for model, data, _required in self.samples():
            with self.subTest(model=model.__name__):
                self.assertIsInstance(model.model_validate(data), model)
        project = VideoProject.model_validate(self.data)
        self.assertIsInstance(project.id, UUID)
        self.assertEqual(project.topic, "How does a 3D printer know where to move?")
        self.assertEqual(project.scripts[0].target_duration_seconds, 75)
        self.assertEqual(project.scripts[0].estimated_speech_duration_seconds, 75)

    def test_minimal_project_has_no_review_or_approval(self) -> None:
        project = VideoProject(topic="A future topic")
        self.assertEqual(project.platform, "tiktok")
        self.assertEqual(project.research_briefs, ())
        self.assertEqual(project.fact_check_reports, ())
        self.assertEqual(project.script_approvals, ())

    def test_required_fields(self) -> None:
        for model, sample, required in self.samples():
            with self.subTest(model=model.__name__, field=required):
                data = deepcopy(sample)
                del data[required]
                with self.assertRaises(ValidationError):
                    model.model_validate(data)

    def test_unknown_fields_and_schema_versions_are_rejected(self) -> None:
        for model, sample, _required in self.samples():
            for change in ({"misspelled_field": "value"}, {"schema_version": "2.0"}):
                with self.subTest(model=model.__name__, change=change):
                    with self.assertRaises(ValidationError):
                        model.model_validate({**sample, **change})

    def test_invalid_field_values(self) -> None:
        cases = [
            (VideoProject, self.data, "topic", "   "),
            (VideoProject, self.data, "id", "not-a-uuid"),
            (VideoProject, self.data, "platform", "youtube"),
            (Source, self.data["research_briefs"][0]["sources"][0], "publisher", " "),
            (Source, self.data["research_briefs"][0]["sources"][0], "url", "file:///tmp/a"),
            (Source, self.data["research_briefs"][0]["sources"][0], "retrieval_date", "bad"),
            (ResearchClaim, self.data["research_briefs"][0]["claims"][0], "source_ids", []),
            (ResearchClaim, self.data["research_briefs"][0]["claims"][0], "statement", " "),
            (ResearchBrief, self.data["research_briefs"][0], "sources", []),
            (ResearchBrief, self.data["research_briefs"][0], "claims", []),
            (ScriptSegment, self.data["scripts"][0]["segments"][0], "narration_text", " "),
            (ScriptSegment, self.data["scripts"][0]["segments"][0], "sequence_order", 0),
            (ScriptSegment, self.data["scripts"][0]["segments"][0], "sequence_order", True),
            (VideoScript, self.data["scripts"][0], "revision", 0),
            (VideoScript, self.data["scripts"][0], "revision", True),
            (VideoScript, self.data["scripts"][0], "segments", []),
            (FactCheckFinding, self.data["fact_check_reports"][0]["findings"][0], "rationale", " "),
            (ScriptApproval, self.data["script_approvals"][0], "approved_by", " "),
            (
                ScriptApproval,
                self.data["script_approvals"][0],
                "approved_at",
                "2026-12-11T12:00:00",
            ),
        ]
        for model, sample, field, value in cases:
            with self.subTest(model=model.__name__, field=field, value=value):
                with self.assertRaises(ValidationError):
                    model.model_validate({**sample, field: value})

    def test_source_requires_excerpts_or_notes(self) -> None:
        source = self.data["research_briefs"][0]["sources"][0]
        with self.assertRaisesRegex(ValidationError, "excerpts or notes"):
            Source.model_validate({**source, "excerpts": [], "notes": None})
        self.assertIsNotNone(Source.model_validate({**source, "excerpts": []}).notes)
        self.assertTrue(Source.model_validate({**source, "notes": None}).excerpts)

    def test_publication_date_cannot_follow_retrieval(self) -> None:
        source = self.data["research_briefs"][0]["sources"][0]
        with self.assertRaisesRegex(ValidationError, "publication_date"):
            Source.model_validate({**source, "publication_date": "2027-01-01"})
        without_date = Source.model_validate({**source, "publication_date": None})
        self.assertIsNone(without_date.publication_date)

    def test_invalid_target_durations(self) -> None:
        script = self.data["scripts"][0]
        for value in (64.9, 90.1, 0, -1, float("inf"), float("nan"), "75", True):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    VideoScript.model_validate({**script, "target_duration_seconds": value})
        for boundary in (65, 90):
            parsed = VideoScript.model_validate(
                {**script, "target_duration_seconds": boundary}
            )
            self.assertEqual(parsed.target_duration_seconds, boundary)

    def test_invalid_estimated_segment_durations(self) -> None:
        segment = self.data["scripts"][0]["segments"][0]
        for value in (0, -1, float("inf"), float("nan"), "10", True):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    ScriptSegment.model_validate({**segment, "estimated_duration_seconds": value})

    def test_draft_estimate_is_separate_from_target_and_measured_audio(self) -> None:
        data = self.data["scripts"][0]
        data["segments"][0]["estimated_duration_seconds"] = 100
        script = VideoScript.model_validate(data)
        self.assertEqual(script.target_duration_seconds, 75)
        self.assertEqual(script.estimated_speech_duration_seconds, 165)
        self.assertNotIn("estimated_speech_duration_seconds", script.model_dump())
        with self.assertRaises(ValidationError):
            VideoScript.model_validate({**data, "measured_audio_duration_seconds": 165})

    def test_segment_sequence_must_be_consecutive_and_ordered(self) -> None:
        for orders in ([0, 1, 2], [1, 1, 2], [1, 3, 4], [3, 2, 1]):
            with self.subTest(orders=orders):
                data = deepcopy(self.data["scripts"][0])
                for segment, order in zip(data["segments"], orders):
                    segment["sequence_order"] = order
                with self.assertRaises(ValidationError):
                    VideoScript.model_validate(data)

    def test_duplicate_ids_and_references_are_rejected(self) -> None:
        for collection in ("sources", "claims"):
            with self.subTest(collection=collection):
                data = deepcopy(self.data["research_briefs"][0])
                data[collection].append(deepcopy(data[collection][0]))
                with self.assertRaisesRegex(ValidationError, "unique"):
                    ResearchBrief.model_validate(data)
        for collection in ("research_briefs", "scripts", "fact_check_reports", "script_approvals"):
            with self.subTest(collection=collection):
                data = deepcopy(self.data)
                data[collection].append(deepcopy(data[collection][0]))
                with self.assertRaisesRegex(ValidationError, "unique"):
                    VideoProject.model_validate(data)
        script = deepcopy(self.data["scripts"][0])
        script["segments"][1]["id"] = script["segments"][0]["id"]
        with self.assertRaisesRegex(ValidationError, "unique"):
            VideoScript.model_validate(script)
        for model, sample, field in (
            (ResearchClaim, self.data["research_briefs"][0]["claims"][0], "source_ids"),
            (ScriptSegment, self.data["scripts"][0]["segments"][1], "claim_ids"),
            (FactCheckFinding, self.data["fact_check_reports"][0]["findings"][0], "source_ids"),
        ):
            with self.subTest(model=model.__name__):
                with self.assertRaisesRegex(ValidationError, "unique"):
                    model.model_validate({**sample, field: sample[field] * 2})

    def test_claim_source_references_resolve_within_research_brief(self) -> None:
        data = self.data["research_briefs"][0]
        data["claims"][0]["source_ids"] = [UNKNOWN_ID]
        with self.assertRaisesRegex(ValidationError, "claim sources reference unknown"):
            ResearchBrief.model_validate(data)

    def test_script_requires_known_brief_and_claims(self) -> None:
        self.data["scripts"][0]["research_brief_id"] = UNKNOWN_ID
        with self.assertRaisesRegex(ValidationError, "unknown research brief"):
            VideoProject.model_validate(self.data)
        self.data["scripts"][0]["research_brief_id"] = self.data["research_briefs"][0]["id"]
        self.data["scripts"][0]["segments"][1]["claim_ids"] = [UNKNOWN_ID]
        with self.assertRaisesRegex(ValidationError, "segment claims reference unknown"):
            VideoProject.model_validate(self.data)

    def test_claims_from_another_brief_are_not_accepted(self) -> None:
        another_brief = deepcopy(self.data["research_briefs"][0])
        another_brief["id"] = str(uuid4())
        another_brief["claims"][0]["id"] = UNKNOWN_ID
        self.data["research_briefs"].append(another_brief)
        self.data["scripts"][0]["segments"][1]["claim_ids"] = [UNKNOWN_ID]
        with self.assertRaisesRegex(ValidationError, "segment claims reference unknown"):
            VideoProject.model_validate(self.data)

    def test_every_artifact_must_belong_to_its_project(self) -> None:
        for collection in ("research_briefs", "scripts", "fact_check_reports", "script_approvals"):
            with self.subTest(collection=collection):
                data = deepcopy(self.data)
                data[collection][0]["project_id"] = UNKNOWN_ID
                with self.assertRaisesRegex(ValidationError, "project_id must match"):
                    VideoProject.model_validate(data)

    def test_all_four_finding_statuses(self) -> None:
        sample = self.data["fact_check_reports"][0]["findings"][0]
        for status in FactCheckStatus:
            with self.subTest(status=status):
                finding = FactCheckFinding.model_validate({**sample, "status": status.value})
                self.assertEqual(finding.status, status)
        for status in ("verified", "", "SUPPORTED"):
            with self.subTest(status=status):
                with self.assertRaises(ValidationError):
                    FactCheckFinding.model_validate({**sample, "status": status})

    def test_supported_and_contradicted_findings_require_evidence(self) -> None:
        sample = self.data["fact_check_reports"][0]["findings"][0]
        for status in FactCheckStatus:
            with self.subTest(status=status):
                data = {**sample, "status": status, "source_ids": []}
                if status in (FactCheckStatus.SUPPORTED, FactCheckStatus.CONTRADICTED):
                    with self.assertRaisesRegex(ValidationError, "require source IDs"):
                        FactCheckFinding.model_validate(data)
                else:
                    self.assertEqual(FactCheckFinding.model_validate(data).source_ids, ())

    def test_empty_findings_never_mean_supported(self) -> None:
        report = self.data["fact_check_reports"][0]
        del report["status"]
        report["findings"] = []
        project = VideoProject.model_validate(self.data)
        self.assertEqual(project.fact_check_reports[0].status, FactCheckReportStatus.NOT_REVIEWED)
        for status in ("supported", "needs_revision", "incomplete", "verified"):
            with self.subTest(status=status):
                with self.assertRaises(ValidationError):
                    FactCheckReport.model_validate({**report, "status": status})

    def test_not_reviewed_cannot_have_findings(self) -> None:
        data = self.data["fact_check_reports"][0]
        with self.assertRaisesRegex(ValidationError, "cannot contain findings"):
            FactCheckReport.model_validate({**data, "status": "not_reviewed"})

    def test_report_outcome_must_match_findings(self) -> None:
        for status in ("unsupported", "uncertain", "contradicted"):
            with self.subTest(status=status):
                data = deepcopy(self.data)
                report = data["fact_check_reports"][0]
                report["findings"][0]["status"] = status
                with self.assertRaisesRegex(ValidationError, "every finding to be supported"):
                    VideoProject.model_validate(data)
                report["status"] = "needs_revision"
                self.assertEqual(
                    VideoProject.model_validate(data).fact_check_reports[0].status,
                    FactCheckReportStatus.NEEDS_REVISION,
                )
        with self.assertRaisesRegex(ValidationError, "require an unresolved finding"):
            FactCheckReport.model_validate(
                {**self.data["fact_check_reports"][0], "status": "needs_revision"}
            )

    def test_report_coverage_cannot_omit_narrated_claims(self) -> None:
        report = self.data["fact_check_reports"][0]
        report["findings"].pop()
        with self.assertRaisesRegex(ValidationError, "cover every narrated claim"):
            VideoProject.model_validate(self.data)
        report["status"] = "incomplete"
        self.assertEqual(
            VideoProject.model_validate(self.data).fact_check_reports[0].status,
            FactCheckReportStatus.INCOMPLETE,
        )

    def test_full_coverage_cannot_be_labeled_incomplete(self) -> None:
        self.data["fact_check_reports"][0]["status"] = "incomplete"
        with self.assertRaisesRegex(ValidationError, "leave narrated claims unreviewed"):
            VideoProject.model_validate(self.data)

    def test_finding_claim_and_source_references(self) -> None:
        for field, message in (("claim_id", "finding claims"), ("source_ids", "finding sources")):
            with self.subTest(field=field):
                data = deepcopy(self.data)
                finding = data["fact_check_reports"][0]["findings"][0]
                finding[field] = [UNKNOWN_ID] if field == "source_ids" else UNKNOWN_ID
                with self.assertRaisesRegex(ValidationError, message):
                    VideoProject.model_validate(data)

    def test_report_cannot_review_a_claim_unused_by_the_script(self) -> None:
        self.data["scripts"][0]["segments"][2]["claim_ids"] = []
        with self.assertRaisesRegex(ValidationError, "finding claims reference unknown"):
            VideoProject.model_validate(self.data)

    def test_duplicate_findings_cannot_inflate_review_coverage(self) -> None:
        for preserve_id in (True, False):
            with self.subTest(preserve_id=preserve_id):
                data = deepcopy(self.data["fact_check_reports"][0])
                finding = deepcopy(data["findings"][0])
                if not preserve_id:
                    finding["id"] = str(uuid4())
                data["findings"].append(finding)
                with self.assertRaisesRegex(ValidationError, "unique"):
                    FactCheckReport.model_validate(data)

    def test_report_identifies_existing_script_revision(self) -> None:
        self.data["fact_check_reports"][0]["script_revision"] = 2
        with self.assertRaisesRegex(ValidationError, "unknown script revision"):
            VideoProject.model_validate(self.data)

    def test_approval_requires_explicit_revision_identification(self) -> None:
        approval = self.data["script_approvals"][0]
        for field in ("project_id", "script_id", "script_revision", "approved_at"):
            with self.subTest(field=field):
                data = deepcopy(approval)
                del data[field]
                with self.assertRaises(ValidationError):
                    ScriptApproval.model_validate(data)
        for revision in (0, -1, True, "1"):
            with self.subTest(revision=revision):
                with self.assertRaises(ValidationError):
                    ScriptApproval.model_validate({**approval, "script_revision": revision})

    def test_approval_cannot_target_an_unknown_script_or_revision(self) -> None:
        for change in ({"script_id": UNKNOWN_ID}, {"script_revision": 2}):
            with self.subTest(change=change):
                data = deepcopy(self.data)
                data["script_approvals"][0].update(change)
                with self.assertRaisesRegex(
                    ValidationError, "approval references an unknown script revision"
                ):
                    VideoProject.model_validate(data)

    def test_new_revision_does_not_retarget_old_approval(self) -> None:
        new_script = deepcopy(self.data["scripts"][0])
        new_script["revision"] = 2
        new_script["segments"][0]["narration_text"] = "SYNTHETIC revised hook."
        self.data["scripts"].append(new_script)
        project = VideoProject.model_validate(self.data)
        self.assertEqual([script.revision for script in project.scripts], [1, 2])
        self.assertEqual(project.script_approvals[0].script_revision, 1)

    def test_approval_record_does_not_implement_a_workflow(self) -> None:
        self.data["fact_check_reports"] = []
        project = VideoProject.model_validate(self.data)
        self.assertEqual(project.script_approvals[0].script_revision, 1)

    def test_json_round_trip_for_every_model(self) -> None:
        for model, sample, _required in self.samples():
            with self.subTest(model=model.__name__):
                record = model.model_validate(sample)
                self.assertEqual(model.model_validate_json(record.model_dump_json()), record)
                self.assertEqual(
                    model.model_validate_json(json.dumps(record.model_dump(mode="json"))), record
                )

    def test_json_input_runs_aggregate_validation(self) -> None:
        self.data["research_briefs"][0]["claims"][0]["source_ids"] = [UNKNOWN_ID]
        with self.assertRaises(ValidationError):
            VideoProject.model_validate_json(json.dumps(self.data))

    def test_snapshots_cannot_be_mutated_in_place(self) -> None:
        project = VideoProject.model_validate(self.data)
        with self.assertRaises(ValidationError):
            project.scripts[0].revision = 2
        self.assertIsInstance(project.scripts, tuple)
        self.assertIsInstance(project.scripts[0].segments, tuple)


if __name__ == "__main__":
    unittest.main()
