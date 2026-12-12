"""Synthetic research-to-script handoff: python -m scripts.demo_scriptwriting."""

import json
from pathlib import Path

from scripts.demo_research import generate_demo_research
from studioflow_ai.agents import ScriptwritingAgent, ScriptwritingRequest, ScriptwritingResult
from studioflow_ai.models import VideoProject, VideoScript
from studioflow_ai.providers import MockAIProvider


def generate_demo_scriptwriting(
    *, include_unsupported_assertion: bool = False,
) -> tuple[VideoProject, ScriptwritingResult]:
    """Run both real workers with canned responses for sequential demos."""
    project, research_result = generate_demo_research()
    fixture = (
        Path(__file__).resolve().parents[1]
        / "tests" / "fixtures" / "synthetic_scriptwriting.json"
    )
    canned_script = VideoScript.model_validate_json(fixture.read_text())
    if include_unsupported_assertion:
        # Prepare a negative mock fixture BEFORE generation, never rewrite output.
        data = canned_script.model_dump(mode="json")
        data["revision"] = 2
        data["segments"][0]["narration_text"] = (
            "SYNTHETIC assertion: this imaginary printer teleports instantly."
        )
        canned_script = VideoScript.model_validate(data)
    request = ScriptwritingRequest(
        project_id=project.id,
        topic=project.topic,
        research=research_result,  # Actual upstream output, not reloaded research.
        script_id=canned_script.id,
        revision=canned_script.revision,
        editorial_angle="Use a clearly fictional route analogy",
        tone="Curious and approachable",
    )
    provider = MockAIProvider([canned_script.model_dump_json()])
    result = ScriptwritingAgent(provider).run(request)
    return project, result


def main() -> None:
    project, result = generate_demo_scriptwriting()
    print(json.dumps({
        "topic": project.topic,
        "notice": "SYNTHETIC TEST DATA ONLY — unsuitable for publication.",
        "scriptwriting_result": result.model_dump(mode="json"),
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
