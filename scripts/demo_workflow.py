"""Offline workflow scenarios. Run python -m scripts.demo_workflow [--json]."""

import argparse
import json
from pathlib import Path

from studioflow_ai.models import ResearchBrief, VideoProject
from studioflow_ai.providers import MockAIProvider, ProviderTimeoutError
from studioflow_ai.workflows import ContentWorkflow, WorkflowRequest


def make_demo_configuration(scenario: str):
    """Prepare canned inputs; all execution goes through the real orchestrator."""
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    project = VideoProject.model_validate_json((fixtures / "synthetic_pilot.json").read_text())
    original = project.research_briefs[0]
    research = ResearchBrief(
        id=original.id, project_id=project.id,
        summary="SYNTHETIC workflow research fixture; no verified facts.",
        sources=original.sources[:1], claims=original.claims[:1],
    )
    script = json.loads((fixtures / "synthetic_scriptwriting.json").read_text())
    review = json.loads((fixtures / "synthetic_factchecking.json").read_text())["complete_review"]
    if scenario == "revision_required":
        # Negative canned response, prepared before any generation, not a rewrite.
        script["revision"] = 2
        assertion = "SYNTHETIC assertion: this imaginary printer teleports instantly."
        script["segments"][0]["narration_text"] = assertion
        review["research_report"]["script_revision"] = 2
        review["segment_reviews"][0].update(status="reviewed", findings=[{
            "id": "83000000-0000-4000-8000-000000000010",
            "assertion": assertion, "status": "unsupported",
            "rationale": "SYNTHETIC finding: the supplied evidence does not support teleportation.",
            "recommended_correction": "Remove the unsupported teleportation assertion.",
        }])
    elif scenario == "review_incomplete":
        review["segment_reviews"] = review["segment_reviews"][1:]
    elif scenario not in {"awaiting_human_review", "provider_failure"}:
        raise ValueError("Unknown demo scenario.")
    providers = (
        MockAIProvider([research.model_dump_json()]),
        MockAIProvider([
            ProviderTimeoutError() if scenario == "provider_failure" else json.dumps(script)
        ]),
        MockAIProvider([json.dumps(review)]),
    )
    request = WorkflowRequest(
        project_id=project.id, topic=project.topic, sources=original.sources,
        content_category="engineering", input_is_synthetic=True,
        script_id=script["id"], script_revision=script["revision"],
        research_focus=("How are movement instructions prepared?",),
        editorial_angle="Use a clearly fictional route analogy", tone="Curious and approachable",
    )
    return providers, request


def make_demo_workflow(scenario: str):
    providers, request = make_demo_configuration(scenario)
    return ContentWorkflow(*providers), request


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthetic offline workflow demonstration")
    parser.add_argument("--json", action="store_true", help="Print complete workflow JSON")
    args = parser.parse_args()
    results = []
    for scenario in (
        "awaiting_human_review", "revision_required", "provider_failure", "review_incomplete",
    ):
        workflow, request = make_demo_workflow(scenario)
        results.append((scenario, workflow.run(request)))
    if args.json:
        print(json.dumps({
            "notice": "SIMULATED / SYNTHETIC — UNSUITABLE FOR PUBLICATION.",
            "scenarios": [
                {"scenario": name, "result": result.model_dump(mode="json")}
                for name, result in results
            ],
        }, indent=2, ensure_ascii=False))
    else:
        print("SIMULATED / SYNTHETIC — UNSUITABLE FOR PUBLICATION.")
        for name, result in results:
            stages = ", ".join(f"{stage.stage}={stage.status}" for stage in result.stages)
            print(f"{name}: {result.status}; next={result.next_action}")
            print(f"  {stages}")
            if result.failure is not None:
                print(f"  failure={result.failure.code}; "
                      f"research preserved={result.research is not None}")
            if result.scriptwriting is not None:
                print(f"  duration warnings={list(result.scriptwriting.duration_warnings)}")
            print("  human_approval=not_approved; publication_status=not_authorized")


if __name__ == "__main__":
    main()
