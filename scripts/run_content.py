"""Prepare a real content workflow; billable execution requires --provider openai --live."""

import argparse
import json
from pathlib import Path
from typing import get_args
from uuid import UUID, uuid4

from pydantic import ValidationError

from studioflow_ai.agents.research import ContentCategory
from studioflow_ai.production import (
    DEFAULT_AUDIENCE, PILOT_TOPIC, SourceInputError, describe_plan, load_source_input,
    prepare_request, production_summary,
)
from studioflow_ai.providers import (
    BudgetLimits, OpenAIProvider, OpenAISettings, ProviderError, SpendingLedger,
)
from studioflow_ai.storage import (
    PersistentWorkflowService, StorageError, WorkflowSaveError,
    WorkspaceRepository, export_run, run_summary,
)
from studioflow_ai.workflows import WorkflowExecutionError


def main(argv: list[str] | None = None, *, client_factory=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topic", default=PILOT_TOPIC)
    parser.add_argument("--category", choices=get_args(ContentCategory), default="engineering")
    parser.add_argument("--audience", default=DEFAULT_AUDIENCE)
    parser.add_argument("--duration", type=float, default=75.0)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--editorial-angle")
    parser.add_argument("--project-id", type=UUID)
    parser.add_argument("--workspace", type=Path, default=Path("data/workspace.sqlite3"))
    parser.add_argument("--ledger", type=Path, default=Path("data/spending.sqlite3"))
    parser.add_argument("--provider", choices=("openai",))
    parser.add_argument("--model", default="gpt-6.1-terra")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--live", action="store_true", help="Authorize up to three billable generation calls")
    modes.add_argument("--dry-run", action="store_true", help="Validate/report only (the default)")
    parser.add_argument("--export", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args(argv)
    if args.live and args.provider != "openai":
        parser.error("--live requires explicit --provider openai")
    run = None
    export_directory = None
    try:
        bundle = load_source_input(args.sources)
        request = prepare_request(
            bundle, topic=args.topic, category=args.category, audience=args.audience,
            duration=args.duration, editorial_angle=args.editorial_angle, project_id=args.project_id,
        )
        settings = OpenAISettings(model=args.model, max_output_tokens=8192)
        # This constructor validates known model/pricing/policy without I/O/key access.
        OpenAIProvider(budget_workflow_id=uuid4(), settings=settings)
        if args.workspace.resolve() == args.ledger.resolve():
            raise ValueError("Workspace and ledger must be separate.")
        if not args.live:
            print(json.dumps(describe_plan(request, settings, workspace=args.workspace,
                                          spending_ledger=args.ledger, source_file=args.sources), indent=2))
            return 0
        if bundle.input_is_synthetic:
            raise SourceInputError()
        ledger = SpendingLedger(args.ledger, limits=BudgetLimits())
        with WorkspaceRepository(args.workspace) as repository:
            repository.register_project(request.project_id, request.topic,
                                        content_category=request.content_category)
            def providers(budget_id):
                return tuple(OpenAIProvider(
                    ledger=ledger, budget_workflow_id=budget_id, settings=settings, allow_live=True,
                    client=client_factory(stage) if client_factory else None,
                ) for stage in ("research", "scriptwriting", "fact_checking"))
            execution_error = None
            try:
                run = PersistentWorkflowService(repository, providers, ledger=ledger).run(request)
            except WorkflowExecutionError as exc:
                execution_error = exc
            if execution_error is not None:
                unsaved = getattr(execution_error, "persistence_error", None)
                if unsaved is not None:
                    raise unsaved
                run = repository.load_run(execution_error.result.workflow_id)
            if args.export:
                export_directory = export_run(repository, run.result.workflow_id)
            summary = production_summary(run, ledger, workspace=args.workspace,
                                         export_directory=export_directory)
            if execution_error is not None:
                summary["error"] = "WorkflowExecutionError"
                summary["message"] = str(execution_error)
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 1 if run.result.status == "failed" or execution_error is not None else 0
    except WorkflowSaveError as exc:
        # Preserve the full validated artifact in command output for manual save
        # recovery; never rerun the workflow or expose private exception details.
        print(json.dumps({"error": "WorkflowSaveError", "message": str(exc), "saved": False,
                          "unsaved_run": exc.run.model_dump(mode="json")}, indent=2))
        return 1
    except (SourceInputError, ProviderError, StorageError) as exc:
        payload = {"error": type(exc).__name__, "message": str(exc)}
        if run is not None:
            payload.update({"run": run_summary(run), "saved": True,
                            "workspace": str(args.workspace),
                            "export_directory": str(export_directory) if export_directory else None})
        print(json.dumps(payload, indent=2))
        return 1
    except (ValidationError, ValueError, OSError):
        print(json.dumps({"error": "ConfigurationError", "message": "Production arguments or paths are invalid."}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
