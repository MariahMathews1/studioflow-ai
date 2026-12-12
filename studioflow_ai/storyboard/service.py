"""Load verified storyboard inputs and save traceable execution records under data/."""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, ConfigDict, ValidationError

from studioflow_ai.models import ContractModel, NonEmptyText, PositiveInteger, VideoScript
from studioflow_ai.narration import NarrationError, find_approval, load_narration, load_saved_script
from studioflow_ai.narration.contracts import NarrationManifest
from studioflow_ai.narration.service import narration_root
from studioflow_ai.storage import SavedWorkflowRun, WorkspaceRepository

from .agent import StoryboardRequest
from .contracts import COMPONENTS, ChannelStyle, StoryboardDraft, StoryboardResult
from .timing import WORD


class StoryboardError(Exception):
    message = "Storyboard operation failed."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)


class StoryboardInputsError(StoryboardError):
    message = ("The saved script, owner approval, and narration manifest do not form one "
               "intact, matching set. Nothing was generated.")


class StoryboardExistsError(StoryboardError):
    message = ("A live storyboard execution already exists for this narration. Inspect it with "
               "the show command, or pass --allow-another to authorize another paid request.")


class StoryboardSaveError(StoryboardError):
    message = "The storyboard record could not be saved."


@dataclass(frozen=True)
class StoryboardInputs:
    run: SavedWorkflowRun
    script: VideoScript
    manifest: NarrationManifest
    narration_directory: Path

    def request(self, **overrides) -> StoryboardRequest:
        return StoryboardRequest(
            workflow_id=self.run.result.workflow_id, script=self.script,
            research=self.run.result.research.brief, narration=self.manifest,
            workflow_is_simulated=self.run.result.is_simulated,
            input_is_synthetic=self.run.result.input_is_synthetic, **overrides,
        )


def load_inputs(
    repository: WorkspaceRepository, data_dir: Path, *, workflow_id: UUID, script_id: UUID,
    revision: int, narration_fingerprint: str,
) -> StoryboardInputs:
    """Exact saved script + matching approval + intact narration (all hashes checked)."""
    run, script = load_saved_script(repository, workflow_id, script_id, revision)
    directory = narration_root(data_dir, script.project_id, script.id, script.revision) / narration_fingerprint
    try:
        manifest = load_narration(directory)
        approval = find_approval(data_dir, run, script)
    except NarrationError:
        raise StoryboardInputsError() from None
    if (manifest.fingerprint != narration_fingerprint or approval is None
            or approval.approval.id != manifest.approval_id or run.result.research is None):
        raise StoryboardInputsError()
    inputs = StoryboardInputs(run, script, manifest, directory)
    try:
        inputs.request()
    except (ValidationError, ValueError):
        raise StoryboardInputsError() from None
    return inputs


# ------------------------------------------------------------------ records

class ExecutionRecord(ContractModel):
    """Written before any provider call, so an interrupted paid request stays traceable."""

    model_config = ConfigDict(hide_input_in_errors=True)

    execution_id: UUID
    kind: Literal["live", "mock_demo"]
    project_id: UUID
    workflow_id: UUID
    script_id: UUID
    script_revision: PositiveInteger
    script_sha256: NonEmptyText
    narration_fingerprint: NonEmptyText
    narration_sha256: NonEmptyText
    provider: NonEmptyText
    model: NonEmptyText
    max_output_tokens: PositiveInteger
    spending_ledger_path: NonEmptyText | None
    budget_scope: Literal["execution_id"] = "execution_id"
    automatic_retries: Literal[0] = 0
    started_at: AwareDatetime


class FailureRecord(ContractModel):
    execution_id: UUID
    error: NonEmptyText
    message: NonEmptyText
    issues: tuple[NonEmptyText, ...] = ()
    failed_at: AwareDatetime
    note: NonEmptyText = ("No storyboard was saved. Any spending reservation remains in the "
                          "ledger under this execution_id; nothing was retried.")


def production_directory(data_dir: Path, manifest: NarrationManifest) -> Path:
    return (Path(data_dir) / "storyboards" / str(manifest.project_id) / str(manifest.script_id)
            / f"r{manifest.script_revision}" / manifest.fingerprint)


def demo_directory(data_dir: Path) -> Path:
    return Path(data_dir) / "demos" / "storyboards"


def _write_new(path: Path, text: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as handle:
            handle.write(text)
    except OSError:
        raise StoryboardSaveError() from None


def start_execution(directory: Path, record: ExecutionRecord) -> Path:
    execution = directory / str(record.execution_id)
    _write_new(execution / "execution.json", record.model_dump_json(indent=2) + "\n")
    return execution


def save_result(execution: Path, result: StoryboardResult) -> Path:
    path = execution / "storyboard.json"
    _write_new(path, result.model_dump_json(indent=2) + "\n")
    return path


def save_failure(execution: Path, exc: Exception) -> Path:
    issues = tuple(f"{'.'.join(map(str, issue.location))}:{issue.error_type}"
                   for issue in getattr(exc, "issues", ()) or ())
    record = FailureRecord(execution_id=UUID(execution.name), error=type(exc).__name__,
                           message=str(exc), issues=issues, failed_at=datetime.now(timezone.utc))
    path = execution / "failure.json"
    _write_new(path, record.model_dump_json(indent=2) + "\n")
    return path


def list_executions(directory: Path) -> list[dict]:
    """Every execution under a narration, including interrupted or failed ones."""
    entries = []
    if not directory.is_dir():
        return entries
    for execution in sorted(path for path in directory.iterdir() if path.is_dir()):
        try:
            record = ExecutionRecord.model_validate_json((execution / "execution.json").read_text("utf-8"))
        except (OSError, UnicodeError, ValidationError):
            entries.append({"directory": str(execution), "status": "unreadable"})
            continue
        status = ("completed" if (execution / "storyboard.json").is_file()
                  else "failed" if (execution / "failure.json").is_file() else "started_without_result")
        entries.append({"execution_id": str(record.execution_id), "kind": record.kind,
                        "status": status, "started_at": record.started_at.isoformat(),
                        "directory": str(execution)})
    return sorted(entries, key=lambda entry: entry.get("started_at", ""))


def load_result(path: Path) -> StoryboardResult:
    try:
        return StoryboardResult.model_validate_json(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValidationError):
        raise StoryboardError("The storyboard file is missing or invalid.") from None


# ------------------------------------------------------------- mock content

DEMO_COMPONENTS = ("animated_text", "layer_stack", "path_tracing", "coordinate_grid",
                   "motion_graph", "flow_diagram")


def demo_draft(script: VideoScript) -> StoryboardDraft:
    """A deterministic, obviously simulated draft built from the script's own words."""
    scenes = []
    for index, segment in enumerate(script.segments):
        tokens = WORD.findall(segment.narration_text)
        count = 1 + (len(tokens) >= 20) + (len(tokens) >= 35)
        positions = [round(i * len(tokens) / count) for i in range(count)]
        component = DEMO_COMPONENTS[index % len(DEMO_COMPONENTS)]
        beats = [{
            "narration_cue": " ".join(tokens[position:position + 3]),
            "component": component if order == 0 else "animated_text",
            "animation": "draw_on" if order == 0 else "fade_in",
            "visual_description": "SIMULATED MOCK BEAT for pipeline demonstration only.",
            "on_screen_text": [" ".join(tokens[position:position + 2])],
            "graphic_elements": [{"kind": "label", "label": None, "color_role": "primary"}],
            "motion": "Mock motion: element eases in from below.",
            "is_illustrative_example": False, "claim_ids": [str(c) for c in segment.claim_ids],
            "asset_requirements": [],
        } for order, position in enumerate(positions)]
        scenes.append({
            "segment_id": str(segment.id), "visual_description": "SIMULATED MOCK SCENE.",
            "layout": "centered", "transition_in": "none" if index == 0 else "crossfade",
            "claim_ids": [str(c) for c in segment.claim_ids], "beats": beats,
        })
    return StoryboardDraft.model_validate({
        "title": "SIMULATED MOCK STORYBOARD", "scenes": scenes,
        "visual_summary": "Deterministic mock output; not a creative plan.",
    })


def component_catalog() -> list[dict]:
    return [spec.model_dump(mode="json", exclude={"schema_version"}) for spec in COMPONENTS.values()]


def summarize(result: StoryboardResult) -> dict:
    board = result.storyboard
    return {
        "storyboard_id": str(board.id), "execution_id": str(result.execution_id),
        "project_id": str(board.project_id), "workflow_id": str(board.workflow_id),
        "script_id": str(board.script_id), "script_revision": board.script_revision,
        "narration_fingerprint": board.narration_fingerprint,
        "narration_duration_seconds": board.narration_duration_seconds,
        "total_frames": board.total_frames, "title": board.title,
        "provider": result.provider, "model": result.model, "request_id": result.request_id,
        "usage": result.usage.model_dump(mode="json") if result.usage else None,
        "is_simulated": result.is_simulated, "review_status": result.review_status,
        "visual_fact_check_status": result.visual_fact_check_status,
        "publication_status": result.publication_status,
        "component_renderer_status": result.component_renderer_status,
        "review_flag_count": len(result.review_flags),
        "scenes": [{
            "scene_id": scene.scene_id, "start": scene.start_seconds, "end": scene.end_seconds,
            "frames": [scene.start_frame, scene.end_frame], "layout": scene.layout,
            "beats": [{"beat_id": beat.beat_id, "start": beat.start_seconds, "end": beat.end_seconds,
                       "component": beat.component, "animation": beat.animation,
                       "on_screen_text": list(beat.on_screen_text)} for beat in scene.beats],
        } for scene in board.scenes],
        "notice": result.notice,
    }


def dumps(payload: dict) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False)
