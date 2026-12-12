"""Synthetic offline persistence demo, isolated from workspace and spending files."""

import argparse
import json
from pathlib import Path
from uuid import uuid4

from scripts.demo_workflow import make_demo_configuration
from studioflow_ai.storage import (
    PersistentWorkflowService, StorageError, WorkspaceRepository, export_run, run_summary,
)


def demonstrate(directory: Path) -> dict:
    # A new directory every time; never open production workspace/spending files.
    directory = Path(directory) / str(uuid4())
    directory.mkdir(parents=True, exist_ok=False)
    database = directory / "workspace.sqlite3"
    saved = []
    with WorkspaceRepository(database) as repository:
        for scenario in ("awaiting_human_review", "provider_failure"):
            providers, request = make_demo_configuration(scenario)
            repository.register_project(request.project_id, request.topic,
                                        content_category=request.content_category)
            service = PersistentWorkflowService(repository, lambda budget_id: providers)
            saved.append(service.run(request))
        project_id = request.project_id
    # The first connection is closed before opening another repository instance.
    reloaded = []
    with WorkspaceRepository(database, create=False) as reopened:
        project = reopened.get_project(project_id)
        for original in saved:
            loaded = reopened.load_run(original.result.workflow_id)
            export_directory = export_run(reopened, loaded.result.workflow_id)
            reloaded.append({
                **run_summary(loaded), "round_trip_equal": loaded == original,
                "export_directory": str(export_directory),
                "exported_files": sorted(path.name for path in export_directory.iterdir()),
            })
    return {
        "notice": "SIMULATED / SYNTHETIC — UNSUITABLE FOR PUBLICATION. No paid calls.",
        "database": str(database), "connection_reopened": True,
        "project": project.model_dump(mode="json"), "runs": reloaded,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("data/demos/persistence"))
    args = parser.parse_args(argv)
    try:
        print(json.dumps(demonstrate(args.directory), indent=2, ensure_ascii=False))
        return 0
    except StorageError as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
