"""VisualCompositionAgent CLI: offline plan/demo/show; one explicitly live attempt."""

import argparse
from pathlib import Path

from studioflow_ai.narration import NarrationError
from studioflow_ai.providers import (
    BudgetLimits, MockAIProvider, OpenAIProvider, OpenAISettings, ProviderError,
)
from studioflow_ai.providers.budget import SpendingLedger
from studioflow_ai.storage import StorageError
from studioflow_ai.storyboard.service import StoryboardError
from studioflow_ai.visual.agent import MAX_OUTPUT_TOKENS, VisualCompositionAgent, VisualCompositionInputError, build_generation_request
from studioflow_ai.visual.demo import demo_inputs
from studioflow_ai.visual.service import (
    CompositionStorageError, VisualCompositionExecutionError, capacity_report, load_inputs, load_result, root_directory,
    run_recorded, save_result, start_execution,
)
import json


LIVE_LIMITS = BudgetLimits(max_calls_per_workflow=1)


class ObservedProvider:
    """Keep response usage on local validation failure, without logging content."""
    def __init__(self, provider):
        self.provider = provider
        self.response = None

    def generate(self, request):
        self.response = self.provider.generate(request)
        return self.response


def summary(result) -> dict:
    return {
        "execution_id": str(result.execution_id), "composition_id": result.composition.composition_id,
        "project_id": str(result.project_id), "workflow_id": str(result.workflow_id),
        "storyboard_id": str(result.composition.identity.storyboard_id),
        "script_id": str(result.composition.identity.script_id), "script_revision": result.script_revision,
        "narration_fingerprint": result.composition.identity.narration_fingerprint,
        "provider": result.provider, "model": result.model, "request_id": result.request_id,
        "generated_at": result.generated_at.isoformat(),
        "budget_workflow_id": str(result.budget_workflow_id) if result.budget_workflow_id else None,
        "spending_ledger_path": result.spending_ledger_path,
        "usage": result.usage.model_dump(mode="json") if result.usage else None,
        "is_simulated": result.is_simulated, "input_is_synthetic": result.input_is_synthetic,
        "validation_status": result.validation_status, "validation_rule_codes": result.validation_rule_codes,
        "creative_warnings": [warning.model_dump(mode="json") for warning in result.creative_warnings],
        "layout_adjustments": [change.model_dump(mode="json") for change in result.layout_adjustments],
        "scene_count": len(result.composition.scenes), "total_frames": sum(
            beat.duration_frames for scene in result.outline.scenes for beat in scene.beats),
        "human_review_status": result.human_review_status, "visual_fact_check_status": result.visual_fact_check_status,
        "publication_status": result.publication_status,
        "notice": result.composition.notice,
    }


def main(argv: list[str] | None = None, *, client_factory=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--workspace", type=Path, default=Path("data/workspace.sqlite3"))
    parser.add_argument("--ledger", type=Path, default=Path("data/spending.sqlite3"))
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan")
    plan.add_argument("--storyboard-file", type=Path)
    plan.add_argument("--example", choices=("lidar-synthetic",))
    plan.add_argument("--scenes", type=int, choices=(1, 6), default=1)
    plan.add_argument("--model", default="gpt-6.1-terra")
    demo = commands.add_parser("demo")
    demo.add_argument("--scenes", type=int, choices=(1, 6), default=1)
    generate = commands.add_parser("generate")
    generate.add_argument("--storyboard-file", type=Path, required=True)
    generate.add_argument("--model", default="gpt-6.1-terra")
    generate.add_argument("--provider", choices=("openai",))
    generate.add_argument("--live", action="store_true")
    generate.add_argument("--allow-another", action="store_true")
    show = commands.add_parser("show")
    show.add_argument("--file", type=Path, required=True)
    show.add_argument("--full", action="store_true")
    from scripts.visual_scenes import add_commands, run as run_scene_command
    add_commands(commands)
    args = parser.parse_args(argv)
    if args.command.startswith("scene-"):
        return run_scene_command(args, client_factory=client_factory)
    if args.command == "plan" and bool(args.storyboard_file) == bool(args.example):
        parser.error("plan requires exactly one of --storyboard-file or --example lidar-synthetic")
    if args.command == "generate" and args.live and args.provider != "openai":
        parser.error("--live requires --provider openai")
    try:
        if args.command == "show":
            result = load_result(args.file)
            print(json.dumps(result.model_dump(mode="json") if args.full else summary(result), indent=2))
            return 0
        if args.command == "demo" or getattr(args, "example", None):
            request, draft = demo_inputs(scene_count=args.scenes)
        else:
            request = load_inputs(args.workspace, args.data_dir, args.storyboard_file)
            draft = None
        generation = build_generation_request(request)
        if args.command != "demo":
            generation = generation.model_copy(update={"model": args.model})
        capacity = capacity_report(request, generation)
        if args.command == "plan" or args.command == "generate" and not args.live:
            print(json.dumps({"mode": "dry_run", "network_requests": 0, "credentials_read": False,
                              "storage_writes": False, "capacity": capacity,
                              "budget": LIVE_LIMITS.model_dump(mode="json"), "automatic_retries": 0,
                              "planned_attempts": 1, "model": generation.model or "gpt-6.1-terra"}, indent=2))
            return 0
        demo_mode = args.command == "demo"
        directory = root_directory(args.data_dir, request, demo=demo_mode)
        ledger = None
        if demo_mode:
            provider = MockAIProvider([draft.model_dump_json()])
        else:
            if not capacity["fits_single_request"]:
                print(json.dumps({"error": "CapacityLimit", "capacity": capacity}, indent=2))
                return 1
            if (request.context.input_is_synthetic or request.storyboard.is_simulated
                    or request.context.workflow_is_simulated is not False or request.context.narration.model.is_fake):
                raise VisualCompositionInputError()
            if args.ledger.resolve() == args.workspace.resolve():
                raise VisualCompositionInputError()
            if directory.exists() and any(directory.glob("*/execution.json")) and not args.allow_another:
                print(json.dumps({"error": "ExistingExecution", "message": "Inspect existing attempts or explicitly pass --allow-another."}))
                return 1
            # Validate capability/pricing before opening a spending file.
            settings = OpenAISettings(model=args.model, max_output_tokens=MAX_OUTPUT_TOKENS)
            OpenAIProvider(budget_workflow_id=request.execution_id, settings=settings)
            ledger = SpendingLedger(args.ledger, limits=LIVE_LIMITS)
            provider = OpenAIProvider(budget_workflow_id=request.execution_id, ledger=ledger, settings=settings,
                                      allow_live=True, client=client_factory() if client_factory else None)
        ledger_path = str(ledger.path.resolve()) if ledger else None
        execution = start_execution(directory, request, kind="mock_demo" if demo_mode else "live",
                                    model="mock-v1" if demo_mode else args.model, ledger_path=ledger_path)
        observed = ObservedProvider(provider)
        try:
            result = run_recorded(VisualCompositionAgent(observed), request, execution,
                                  ledger_path=ledger_path, observed=observed)
        except ProviderError as exc:
            print(json.dumps({"error": type(exc).__name__, "message": str(exc),
                              "execution_directory": str(execution),
                              "validation_rule_codes": [issue.error_type for issue in getattr(exc, "issues", ())],
                              "local_spending": [row.model_dump(mode="json") for row in ledger.records()
                                                 if row.workflow_id == request.execution_id] if ledger else None}, indent=2))
            return 1
        path = save_result(execution, result)
        print(json.dumps({**summary(result), "result_file": str(path.resolve()),
                          "renderer_input": str((execution / "renderer-input.json").resolve()),
                          "capacity": capacity,
                          "local_spending": [row.model_dump(mode="json") for row in ledger.records()
                                             if row.workflow_id == request.execution_id] if ledger else None}, indent=2))
        return 0
    except (VisualCompositionInputError, CompositionStorageError, ProviderError,
            StoryboardError, NarrationError, StorageError, VisualCompositionExecutionError) as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
