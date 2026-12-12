"""Inspect/export a local workspace; no AI providers or network execution."""

import argparse
import json
from pathlib import Path
from typing import get_args
from uuid import UUID, uuid4

from studioflow_ai.agents.research import ContentCategory
from studioflow_ai.storage import (
    DEFAULT_DATABASE, StorageError, WorkspaceRepository, export_run, run_summary,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-project", help="Register metadata only; no research or generation")
    create.add_argument("--topic", required=True)
    create.add_argument("--category", choices=get_args(ContentCategory))
    create.add_argument("--project-id", type=UUID)
    commands.add_parser("projects", help="List projects")
    for command in ("project", "runs", "latest"):
        commands.add_parser(command).add_argument("project_id", type=UUID)
    inspect = commands.add_parser("run", help="Inspect one saved run")
    inspect.add_argument("workflow_id", type=UUID)
    inspect.add_argument("--full", action="store_true", help="Include complete validated artifacts")
    commands.add_parser("export").add_argument("workflow_id", type=UUID)
    args = parser.parse_args(argv)
    try:
        with WorkspaceRepository(args.database, create=args.command == "create-project") as repository:
            if args.command == "create-project":
                payload = {"project": repository.register_project(
                    args.project_id or uuid4(), args.topic, content_category=args.category,
                ).model_dump(mode="json")}
            elif args.command == "projects":
                payload = {"projects": [project.model_dump(mode="json")
                                        for project in repository.list_projects()]}
            elif args.command == "project":
                project = repository.get_project(args.project_id)
                latest = repository.latest_run(args.project_id)
                payload = {"project": project.model_dump(mode="json"),
                           "latest_run": run_summary(latest) if latest else None}
            elif args.command == "runs":
                payload = {"runs": [run_summary(run) for run in repository.list_runs(args.project_id)]}
            elif args.command == "latest":
                latest = repository.latest_run(args.project_id)
                payload = {"run": run_summary(latest) if latest else None}
            elif args.command == "run":
                run = repository.load_run(args.workflow_id)
                payload = {"run": run.model_dump(mode="json") if args.full else run_summary(run)}
            else:
                payload = {"export_directory": str(export_run(repository, args.workflow_id))}
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    except StorageError as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
