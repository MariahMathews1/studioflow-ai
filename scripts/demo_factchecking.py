"""Three-worker synthetic handoff: python -m scripts.demo_factchecking."""

import json
from pathlib import Path

from scripts.demo_scriptwriting import generate_demo_scriptwriting
from studioflow_ai.agents import FactCheckingAgent, FactCheckingRequest
from studioflow_ai.models import ScriptFactCheckReport
from studioflow_ai.providers import MockAIProvider


def main() -> None:
    fixture = Path(__file__).resolve().parents[1] / "tests/fixtures/synthetic_factchecking.json"
    cases = []
    for negative in (False, True):
        project, scriptwriting = generate_demo_scriptwriting(
            include_unsupported_assertion=negative
        )
        data = json.loads(fixture.read_text())["complete_review"]
        if negative:
            # Configure a second fictional reviewer response, retaining all other
            # findings. These are canned outcomes, not inferred by the mock.
            data["research_report"]["script_revision"] = scriptwriting.script.revision
            data["segment_reviews"][0] = {
                "segment_id": str(scriptwriting.script.segments[0].id),
                "status": "reviewed",
                "rationale": "SYNTHETIC review found an uncited assertion in the opening.",
                "findings": [{
                    "id": "83000000-0000-4000-8000-000000000010",
                    "assertion": scriptwriting.script.segments[0].narration_text,
                    "status": "unsupported",
                    "rationale": (
                        "SYNTHETIC finding: supplied excerpts do not support teleportation."
                    ),
                    "recommended_correction": "Remove the unsupported teleportation assertion.",
                }],
            }
        canned_report = ScriptFactCheckReport.model_validate(data)
        request = FactCheckingRequest(
            project_id=project.id,
            research=scriptwriting.research,
            scriptwriting=scriptwriting,
            script_id=scriptwriting.script.id,
            script_revision=scriptwriting.script.revision,
        )
        result = FactCheckingAgent(MockAIProvider([canned_report.model_dump_json()])).run(request)
        cases.append({
            "case": "unsupported_assertion" if negative else "complete_without_blockers",
            "result": result.model_dump(mode="json"),
        })
    print(json.dumps({
        "notice": "SIMULATED / SYNTHETIC TEST DATA — unsuitable for real publication.",
        "cases": cases,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
