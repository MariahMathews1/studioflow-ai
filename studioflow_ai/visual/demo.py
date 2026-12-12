"""An explicitly fictional storyboard handoff derived from the existing LiDAR example.

No research, owner approval, audio, or measured production timing is asserted.
The synthetic manifest uses invented hashes/times and is_fake=True throughout.
"""

from datetime import datetime, timezone
import json
from uuid import uuid4

from studioflow_ai.models import ResearchBrief, ResearchClaim, ScriptApproval, Source, VideoScript
from studioflow_ai.narration.approval import script_sha256
from studioflow_ai.narration.contracts import ApprovalRecord, NarrationManifest
from studioflow_ai.providers import MockAIProvider
from studioflow_ai.storyboard.agent import StoryboardAgent, StoryboardRequest
from .agent import CompositionDraft, EXAMPLES, VisualCompositionRequest


def demo_inputs(*, scene_count: int = 1) -> tuple[VisualCompositionRequest, CompositionDraft]:
    """One scene is the 12-second demo; six scenes are a capacity probe, not a film."""
    original = json.loads((EXAMPLES / "lidar-synthetic.composition.json").read_text())
    outline = json.loads((EXAMPLES / "lidar-synthetic.outline.json").read_text())
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    project_id, workflow_id, brief_id = uuid4(), uuid4(), uuid4()
    text = "Synthetic grid context. Synthetic sensor context. Synthetic ray example. Synthetic pulse example."
    script = VideoScript(project_id=project_id, research_brief_id=brief_id, revision=1,
                         title="SYNTHETIC TEST DATA: LiDAR-inspired development fixture",
                         segments=tuple({"sequence_order": i + 1, "narration_text": text,
                                         "estimated_duration_seconds": 12.0} for i in range(scene_count)))
    source = Source(title="SYNTHETIC TEST DATA source", publisher="Fictional fixture",
                    url="https://example.invalid/synthetic", retrieval_date=now.date(),
                    excerpts=("SYNTHETIC TEST DATA: no factual device performance is asserted.",))
    brief = ResearchBrief(id=brief_id, project_id=project_id, summary="SYNTHETIC TEST DATA ONLY",
                          sources=(source,), claims=(ResearchClaim(statement="Fictional test claim", source_ids=(source.id,)),))
    approval = ApprovalRecord(workflow_id=workflow_id, script_sha256=script_sha256(script),
                              approval=ScriptApproval(project_id=project_id, script_id=script.id,
                                                      script_revision=1, approved_by="SYNTHETIC TEST RECORD, not owner approval",
                                                      approved_at=now))
    manifest = NarrationManifest.model_validate({
        "fingerprint": "d" * 16, "generated_at": now, "project_id": project_id, "workflow_id": workflow_id,
        "script_id": script.id, "script_revision": 1, "script_sha256": script_sha256(script),
        "script_title": script.title, "approval_id": approval.approval.id,
        "approved_by": approval.approval.approved_by, "approved_at": now,
        "settings": {"pause_seconds": 0.0}, "model": {"provider": "synthetic_fixture", "model": "no-audio",
                                                       "sample_rate": 24000, "is_fake": True},
        "segments": [{"segment_id": segment.id, "sequence_order": segment.sequence_order,
                      "narration_text": text, "word_count": 12, "estimated_duration_seconds": 12.0,
                      "file": f"synthetic-{i}.wav", "sha256": "a" * 64, "measured_duration_seconds": 12.0,
                      "start_seconds": i * 12.0, "end_seconds": (i + 1) * 12.0}
                     for i, segment in enumerate(script.segments)],
        "narration_sha256": "b" * 64,
        "timing": {"measured_duration_seconds": scene_count * 12.0, "estimated_duration_seconds": scene_count * 12.0,
                   "script_target_seconds": 75.0, "fits_target": scene_count == 6,
                   "status": "within_target" if scene_count == 6 else "too_short",
                   "note": "SYNTHETIC invented timing; no audio exists or was measured."},
        "workflow_is_simulated": True, "input_is_synthetic": True,
    })
    context = StoryboardRequest(workflow_id=workflow_id, script=script, research=brief, narration=manifest,
                                workflow_is_simulated=True, input_is_synthetic=True)
    scenes, drafts = [], []
    cues = ("Synthetic grid context", "Synthetic sensor context", "Synthetic ray example", "Synthetic pulse example")
    for i, segment in enumerate(script.segments, start=1):
        scenes.append({
            "segment_id": str(segment.id), "visual_description": "SYNTHETIC sensor, obstacle, ray and pulse; no real device",
            "layout": "grid_focus", "transition_in": "none" if i == 1 else "cut", "claim_ids": [],
            "beats": [{"narration_cue": cues[j], "component": beat["component"], "animation": "draw_on",
                       "visual_description": "SYNTHETIC illustrative geometry, not to scale",
                       "on_screen_text": [], "graphic_elements": [], "motion": "Use catalog motion only",
                       "is_illustrative_example": beat["is_illustrative_example"], "claim_ids": [], "asset_requirements": []}
                      for j, beat in enumerate(outline["scenes"][0]["beats"])],
        })
        visual = json.loads(json.dumps(original["scenes"][0]))
        visual["scene_id"] = f"scene-{i:02d}"
        for element in visual["elements"]:
            element["element_id"] = f"s{i}_{element['element_id']}"
            for step in element["animations"]:
                step["beat_id"] = step["beat_id"].replace("scene-01", f"scene-{i:02d}")
        drafts.append(visual)
    board = StoryboardAgent(MockAIProvider([json.dumps({"title": script.title, "visual_summary": "SYNTHETIC TEST DATA",
                                                       "scenes": scenes})])).run(context)
    return (VisualCompositionRequest(storyboard=board, context=context, approval=approval),
            CompositionDraft(title="SYNTHETIC TEST DATA: LiDAR-inspired mock composition", scenes=drafts))
