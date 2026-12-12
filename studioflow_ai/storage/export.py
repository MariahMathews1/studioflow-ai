"""Immutable, human-readable copies of validated saved artifacts."""

import json
from pathlib import Path
import shutil
from tempfile import mkdtemp
from uuid import UUID

from .contracts import run_summary
from .errors import ArtifactExportError
from .repository import WorkspaceRepository


def export_run(repository: WorkspaceRepository, workflow_id: UUID) -> Path:
    """Export beside the database: exports/<project UUID>/<workflow UUID>/.

    Build in a temporary sibling, then rename. Repeat exports are idempotent only
    when every existing file matches; edited/incomplete exports are not overwritten.
    """
    run = repository.load_run(workflow_id)
    result = run.result
    payloads = {"workflow.json": result.model_dump_json(indent=2) + "\n",
                "summary.json": json.dumps(run_summary(run), indent=2, ensure_ascii=False) + "\n"}
    for name, artifact in (
        ("research", result.research), ("script", result.scriptwriting),
        ("fact_check", result.factchecking),
    ):
        if artifact is not None:
            payloads[f"{name}.json"] = artifact.model_dump_json(indent=2) + "\n"
    root = repository.path.parent / "exports"
    parent = root / str(result.project_id)
    destination = parent / str(result.workflow_id)
    temporary = None
    failed = False
    try:
        # Reject symlink redirection, including existing artifact files.
        if any(path.is_symlink() for path in (root, parent, destination)):
            raise ArtifactExportError()
        parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            entries = tuple(destination.iterdir())
            if ({entry.name for entry in entries} != set(payloads)
                    or any(entry.is_symlink() or not entry.is_file() for entry in entries)
                    or any((destination / name).read_text(encoding="utf-8") != text
                           for name, text in payloads.items())):
                raise ArtifactExportError()
            return destination
        temporary = Path(mkdtemp(prefix=".export-", dir=parent))
        for name, text in payloads.items():
            (temporary / name).write_text(text, encoding="utf-8")
        temporary.rename(destination)
        temporary = None
    except (OSError, UnicodeError):
        failed = True
    finally:
        if temporary is not None:
            shutil.rmtree(temporary, ignore_errors=True)
    if failed:
        raise ArtifactExportError()
    return destination
