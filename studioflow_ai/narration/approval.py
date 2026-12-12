"""Append-only owner approvals of exact saved script revisions (narration scope only).

Records live under <data>/approvals/<project UUID>/<approval UUID>.json. Each file is
created exclusively and never rewritten, so approval history is preserved. The
workspace database schema (version 1) and its saved workflow snapshots are unchanged.
"""

from collections.abc import Callable
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from pydantic import ValidationError

from studioflow_ai.models import ScriptApproval, VideoProject, VideoScript
from studioflow_ai.storage import SavedWorkflowRun, WorkspaceRepository
from studioflow_ai.workflows.contracts import WorkflowStatus

from .contracts import ApprovalRecord
from .providers import NarrationError


class ScriptMismatchError(NarrationError):
    message = "The saved workflow does not contain the requested script ID and revision."


class ApprovalNotAllowedError(NarrationError):
    message = ("Only a script whose workflow is awaiting human review (factual review "
               "ready, no blocking findings) can be approved for narration.")


class ApprovalRequiredError(NarrationError):
    message = ("No owner approval matches this exact saved script revision. Record one with "
               "the approve command before generating production narration.")


class ApprovalDataError(NarrationError):
    message = "A stored approval record is unreadable or invalid. Nothing was changed."


def script_sha256(script: VideoScript) -> str:
    return sha256(script.model_dump_json().encode("utf-8")).hexdigest()


def load_saved_script(
    repository: WorkspaceRepository, workflow_id: UUID, script_id: UUID, revision: int,
) -> tuple[SavedWorkflowRun, VideoScript]:
    """Return the exact saved, validated script; never a copy that could be edited."""
    run = repository.load_run(workflow_id)
    artifact = run.result.scriptwriting
    if artifact is None or (artifact.script.id, artifact.script.revision) != (script_id, revision):
        raise ScriptMismatchError()
    return run, artifact.script


def approvals_directory(data_dir: Path, project_id: UUID) -> Path:
    return Path(data_dir) / "approvals" / str(project_id)


def list_approvals(data_dir: Path, project_id: UUID) -> tuple[ApprovalRecord, ...]:
    directory = approvals_directory(data_dir, project_id)
    if not directory.is_dir():
        return ()
    records = []
    for path in sorted(directory.glob("*.json")):
        try:
            record = ApprovalRecord.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValidationError):
            raise ApprovalDataError() from None
        if path.stem != str(record.approval.id) or record.approval.project_id != project_id:
            raise ApprovalDataError()
        records.append(record)
    return tuple(sorted(records, key=lambda r: (r.approval.approved_at, str(r.approval.id))))


def find_approval(
    data_dir: Path, run: SavedWorkflowRun, script: VideoScript,
) -> ApprovalRecord | None:
    digest = script_sha256(script)
    matches = [record for record in list_approvals(data_dir, script.project_id)
               if (record.workflow_id, record.approval.script_id, record.approval.script_revision,
                   record.script_sha256) == (run.result.workflow_id, script.id, script.revision, digest)]
    return matches[-1] if matches else None


def record_approval(
    repository: WorkspaceRepository, data_dir: Path, *, workflow_id: UUID, script_id: UUID,
    revision: int, approved_by: str, notes: str | None = None,
    now: Callable[[], datetime] | None = None,
) -> tuple[ApprovalRecord, bool]:
    """Record owner approval; returns (record, created). Repeat approvals are idempotent."""
    run, script = load_saved_script(repository, workflow_id, script_id, revision)
    result = run.result
    if result.status != WorkflowStatus.AWAITING_HUMAN_REVIEW:
        raise ApprovalNotAllowedError()
    existing = find_approval(data_dir, run, script)
    if existing is not None:
        return existing, False
    try:
        approval = ScriptApproval(
            project_id=script.project_id, script_id=script.id, script_revision=script.revision,
            approved_by=approved_by, approved_at=(now or (lambda: datetime.now(timezone.utc)))(),
            notes=notes,
        )
        # Reuse the existing aggregate to resolve the approval's exact script revision.
        VideoProject(
            id=result.project_id, topic=result.topic, research_briefs=(result.research.brief,),
            scripts=(script,), fact_check_reports=(result.factchecking.report.research_report,),
            script_approvals=(approval,),
        )
        record = ApprovalRecord(approval=approval, workflow_id=workflow_id,
                                script_sha256=script_sha256(script))
    except (ValidationError, TypeError, ValueError):
        raise NarrationError("Approval input is invalid.") from None
    directory = approvals_directory(data_dir, script.project_id)
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with (directory / f"{approval.id}.json").open("x", encoding="utf-8") as handle:
            handle.write(record.model_dump_json(indent=2) + "\n")
    except OSError:
        raise NarrationError("The approval record could not be saved.") from None
    return record, True
