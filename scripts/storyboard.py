"""StoryboardAgent CLI: dry-run plan, mock demo, authorized live generation, inspection.

plan / generate without --live: offline, no key, no writes, no ledger access.
demo: MockAIProvider on the real saved inputs; output under data/demos/storyboards.
generate --provider openai --live: exactly one bounded, zero-retry request recorded
in the existing spending ledger under a new execution ID.
"""

import argparse
from pathlib import Path
from uuid import UUID, uuid4

from studioflow_ai.narration import NarrationError
from studioflow_ai.providers import (
    BudgetLimits, MockAIProvider, OpenAIProvider, OpenAISettings, ProviderError, SpendingLedger,
)
from studioflow_ai.storage import DEFAULT_DATABASE, StorageError, WorkspaceRepository
from studioflow_ai.storyboard import (
    STORYBOARD_MAX_OUTPUT_TOKENS, StoryboardAgent, build_generation_request, scene_windows,
)
from studioflow_ai.storyboard.service import (
    ExecutionRecord, StoryboardError, StoryboardExistsError, component_catalog, demo_directory,
    demo_draft, dumps, list_executions, load_inputs, load_result, production_directory,
    save_failure, save_result, start_execution, summarize,
)


DEFAULT_LEDGER = Path("data/spending.sqlite3")
LIVE_LIMITS = BudgetLimits(max_calls_per_workflow=1)  # Existing $5 month / $0.50 scope.


def main(argv: list[str] | None = None, *, client_factory=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workspace", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    commands = parser.add_subparsers(dest="command", required=True)

    def identity(command, required=True):
        command.add_argument("--workflow-id", type=UUID, required=required)
        command.add_argument("--script-id", type=UUID, required=required)
        command.add_argument("--revision", type=int, required=required)
        command.add_argument("--narration-fingerprint", required=required)

    def model(command):
        command.add_argument("--model", default="gpt-6.1-terra")

    plan = commands.add_parser("plan", help="Offline dry-run: verify inputs and show the plan")
    identity(plan)
    model(plan)
    identity(commands.add_parser("demo", help="Mock storyboard on the real saved inputs"))
    generate = commands.add_parser("generate", help="Dry-run unless --provider openai --live")
    identity(generate)
    model(generate)
    generate.add_argument("--provider", choices=("openai",))
    generate.add_argument("--live", action="store_true",
                          help="Authorize ONE billable storyboard request")
    generate.add_argument("--allow-another", action="store_true",
                          help="Authorize a new paid request although one already exists")
    show = commands.add_parser("show", help="Inspect saved storyboards")
    identity(show, required=False)
    show.add_argument("--file", type=Path, help="A storyboard.json (e.g. a demo)")
    show.add_argument("--execution-id", type=UUID)
    show.add_argument("--full", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "generate" and args.live and args.provider != "openai":
        parser.error("--live requires explicit --provider openai")
    if args.command == "show" and args.file is None and None in (
            args.workflow_id, args.script_id, args.revision, args.narration_fingerprint):
        parser.error("show needs --file or all four identity options")

    try:
        if args.command == "show" and args.file is not None:
            result = load_result(args.file)
            print(dumps(result.model_dump(mode="json") if args.full else summarize(result)))
            return 0
        with WorkspaceRepository(args.workspace, create=False) as repository:
            inputs = load_inputs(repository, args.data_dir, workflow_id=args.workflow_id,
                                 script_id=args.script_id, revision=args.revision,
                                 narration_fingerprint=args.narration_fingerprint)
        if args.command == "show":
            return show_command(args, inputs)
        if args.command == "demo":
            return demo_command(args, inputs)
        if args.command == "plan" or not args.live:
            print(dumps(dry_run(args, inputs)))
            return 0
        return live_command(args, inputs, client_factory)
    except (StoryboardError, NarrationError, StorageError) as exc:
        print(dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1
    except ProviderError as exc:  # Configuration errors raised before any request.
        print(dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1


def _settings(args) -> OpenAISettings:
    return OpenAISettings(model=args.model, max_output_tokens=STORYBOARD_MAX_OUTPUT_TOKENS)


def dry_run(args, inputs) -> dict:
    request = inputs.request()
    settings = _settings(args)
    # Constructor/estimate validate model, pricing, and size without I/O or key access.
    estimate = OpenAIProvider(budget_workflow_id=uuid4(), settings=settings).estimate(
        build_generation_request(request))
    manifest = inputs.manifest
    return {
        "mode": "dry_run", "network_requests": 0, "credentials_read": False, "storage_writes": False,
        "project_id": str(manifest.project_id), "workflow_id": str(manifest.workflow_id),
        "script_id": str(manifest.script_id), "script_revision": manifest.script_revision,
        "script_sha256": manifest.script_sha256, "narration_fingerprint": manifest.fingerprint,
        "narration_sha256": manifest.narration_sha256, "approval_id": str(manifest.approval_id),
        "narration_duration_seconds": manifest.timing.measured_duration_seconds,
        "identity_checks": "passed (workflow, script revision, script hash, approval, narration hashes)",
        "scene_windows": [{
            "scene": f"scene-{w.sequence_order:02d}", "segment_id": str(w.segment_id),
            "speech_seconds": [w.narration_start, w.narration_end],
            "frames": [w.start_frame, w.end_frame],
        } for w in scene_windows(manifest)],
        "style": request.style.model_dump(mode="json", exclude={"schema_version"}),
        "components": component_catalog(),
        "provider": "openai", "model": settings.model, "planned_requests": 1,
        "automatic_retries": 0, "max_output_tokens": estimate.max_output_tokens,
        "estimated_input_tokens": estimate.input_tokens,
        "estimated_max_cost_usd": str(estimate.estimated_usd),
        "budget": LIVE_LIMITS.model_dump(mode="json"), "spending_ledger": str(args.ledger),
        "existing_executions": list_executions(production_directory(args.data_dir, manifest)),
        "live_command_requires": "--provider openai --live",
    }


def _record(inputs, execution_id, kind, provider, model, ledger_path) -> ExecutionRecord:
    from datetime import datetime, timezone
    manifest = inputs.manifest
    return ExecutionRecord(
        execution_id=execution_id, kind=kind, project_id=manifest.project_id,
        workflow_id=manifest.workflow_id, script_id=manifest.script_id,
        script_revision=manifest.script_revision, script_sha256=manifest.script_sha256,
        narration_fingerprint=manifest.fingerprint, narration_sha256=manifest.narration_sha256,
        provider=provider, model=model, max_output_tokens=STORYBOARD_MAX_OUTPUT_TOKENS,
        spending_ledger_path=ledger_path, started_at=datetime.now(timezone.utc),
    )


def demo_command(args, inputs) -> int:
    execution_id = uuid4()
    provider = MockAIProvider([demo_draft(inputs.script).model_dump_json()])
    execution = start_execution(demo_directory(args.data_dir),
                                _record(inputs, execution_id, "mock_demo", "mock", "mock-v1", None))
    result = StoryboardAgent(provider).run(inputs.request(execution_id=execution_id))
    path = save_result(execution, result)
    print(dumps({"storyboard_file": str(path.resolve()), **summarize(result)}))
    return 0


def live_command(args, inputs, client_factory) -> int:
    directory = production_directory(args.data_dir, inputs.manifest)
    if any(entry.get("kind") != "mock_demo" for entry in list_executions(directory)) and not args.allow_another:
        raise StoryboardExistsError()
    if args.ledger.resolve() == args.workspace.resolve():
        raise StoryboardError("Workspace and spending ledger must be separate files.")
    ledger = SpendingLedger(args.ledger, limits=LIVE_LIMITS)
    execution_id = uuid4()
    provider = OpenAIProvider(
        ledger=ledger, budget_workflow_id=execution_id, settings=_settings(args), allow_live=True,
        client=client_factory() if client_factory else None,
    )
    ledger_path = str(ledger.path.resolve())
    execution = start_execution(directory, _record(inputs, execution_id, "live", "openai",
                                                   args.model, ledger_path))
    spending = lambda: [row.model_dump(mode="json") for row in ledger.records()  # noqa: E731
                        if row.workflow_id == execution_id]
    try:
        result = StoryboardAgent(provider).run(inputs.request(execution_id=execution_id),
                                               spending_ledger_path=ledger_path)
    except ProviderError as exc:
        failure = save_failure(execution, exc)
        print(dumps({"error": type(exc).__name__, "message": str(exc), "execution_id": str(execution_id),
                     "failure_file": str(failure.resolve()), "local_spending": spending()}))
        return 1
    path = save_result(execution, result)
    print(dumps({"storyboard_file": str(path.resolve()), **summarize(result),
                 "local_spending": spending()}))
    return 0


def show_command(args, inputs) -> int:
    directory = production_directory(args.data_dir, inputs.manifest)
    executions = list_executions(directory)
    completed = [e for e in executions if e["status"] == "completed"
                 and (args.execution_id is None or e["execution_id"] == str(args.execution_id))]
    payload = {"storyboard_directory": str(directory), "executions": executions, "storyboard": None}
    if completed:
        result = load_result(Path(completed[-1]["directory"]) / "storyboard.json")
        payload["storyboard"] = result.model_dump(mode="json") if args.full else summarize(result)
    print(dumps(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
