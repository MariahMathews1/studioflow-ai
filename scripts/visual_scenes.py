"""Scene subcommands of scripts.visual_composition. Never called automatically."""

import json
from pathlib import Path

from pydantic import ValidationError

from studioflow_ai.narration import NarrationError
from studioflow_ai.narration.approval import find_approval
from studioflow_ai.providers import MockAIProvider, OpenAIProvider, OpenAISettings, ProviderError, ProviderTimeoutError, SpendingLedger
from studioflow_ai.storage import StorageError, WorkspaceRepository
from studioflow_ai.storyboard.service import StoryboardError, load_inputs as load_storyboard_inputs
from studioflow_ai.visual.agent import VisualCompositionInputError
from studioflow_ai.visual.demo import demo_inputs
from studioflow_ai.visual.scene_agent import ObjectBinding, RecurringGraphic, SceneContent, SceneOperation
from studioflow_ai.visual.scene_store import SceneStore
from studioflow_ai.visual.scene_repair import plan_repair, save_repair
from studioflow_ai.visual.scene_workflow import assemble_saved, plan_scenes, run_scenes
from studioflow_ai.visual.service import CompositionStorageError, VisualCompositionExecutionError, load_inputs


def add_commands(commands):
    for name in ("scene-plan", "scene-generate"):
        parser = commands.add_parser(name)
        inputs = parser.add_mutually_exclusive_group(required=True)
        inputs.add_argument("--execution-dir", type=Path)
        inputs.add_argument("--storyboard-file", type=Path)
        if name == "scene-plan":
            inputs.add_argument("--example", choices=("lidar-synthetic",))
            parser.add_argument("--scenes", type=int, choices=(1, 6), default=6)
        parser.add_argument("--model")
        parser.add_argument("--max-output-tokens", type=int)
        parser.add_argument("--context-file", type=Path, help="JSON recurring_objects and continuity_requirements")
        parser.add_argument("--scene-id")
        if name == "scene-generate":
            mode = parser.add_mutually_exclusive_group()
            mode.add_argument("--live", action="store_true")
            mode.add_argument("--mock", action="store_true")
            parser.add_argument("--provider", choices=("openai",))
            replacement = parser.add_mutually_exclusive_group()
            replacement.add_argument("--regenerate", action="store_true")
            replacement.add_argument("--recover-text-fit", action="store_true",
                                     help="ONE extra attempt after two text-fit-only failures; same execution and spending allowance")
    demo = commands.add_parser("scene-demo")
    demo.add_argument("--failure-middle", action="store_true")
    for name in ("scene-show", "scene-assemble"):
        commands.add_parser(name).add_argument("--execution-dir", type=Path, required=True)
    repair = commands.add_parser("scene-repair", help="Offline, explicit repair of a saved failed scene candidate; no provider call")
    repair.add_argument("--execution-dir", type=Path, required=True)
    repair.add_argument("--scene-id", required=True)
    repair.add_argument("--candidate-file", type=Path, help="Explicit human-edited SceneContent JSON (elements, object_bindings)")
    action = repair.add_mutually_exclusive_group()
    action.add_argument("--save", action="store_true", help="Save a versioned repair artifact without accepting it")
    action.add_argument("--accept", action="store_true", help="Save and accept, only if the scene passes full validation")


def mock_content(operation, scene_id):
    # Only explicitly synthetic mock operations use this deterministic existing
    # fixture. It is not a substitute for genuine production generation.
    if operation.mode != "mock" or not operation.request.context.input_is_synthetic:
        raise VisualCompositionInputError()
    _, draft = demo_inputs(scene_count=6 if len(operation.request.storyboard.storyboard.scenes) > 1 else 1)
    scene = next(s for s in draft.scenes if s.scene_id == scene_id)
    ray = next(e for e in scene.elements if e.component.type == "path_tracing")
    bindings = (ObjectBinding(object_key="ray", element_id=ray.element_id),) if any(o.object_key == "ray" for o in operation.recurring_objects) else ()
    return SceneContent(elements=scene.elements, object_bindings=bindings).model_dump_json()


def verify_saved_context(operation, workspace, data_dir):
    request, board = operation.request, operation.request.storyboard.storyboard
    with WorkspaceRepository(workspace, create=False) as repository:
        inputs = load_storyboard_inputs(repository, data_dir, workflow_id=board.workflow_id,
                                       script_id=board.script_id, revision=board.script_revision,
                                       narration_fingerprint=board.narration_fingerprint)
    fresh = inputs.request(storyboard_id=board.id, execution_id=request.storyboard.execution_id, style=board.style)
    if fresh != request.context or find_approval(data_dir, inputs.run, inputs.script) != request.approval:
        raise VisualCompositionInputError()


def run(args, *, client_factory=None):
    try:
        if args.command == "scene-repair":
            store = SceneStore(args.execution_dir)
            if args.save or args.accept:
                output = save_repair(store, args.scene_id, args.candidate_file, accept=args.accept)
            else:
                output, _ = plan_repair(store, args.scene_id, args.candidate_file)
                output["storage_writes"] = False
            print(json.dumps(output, indent=2))
            return 1 if args.accept and not output["accepted"] else 0
        if args.command in {"scene-show", "scene-assemble"}:
            store = SceneStore(args.execution_dir)
            output = store.inspect() if args.command == "scene-show" else assemble_saved(store)
        elif args.command == "scene-demo":
            request, _ = demo_inputs(scene_count=6)
            operation = SceneOperation(request=request, recurring_objects=(
                RecurringGraphic(object_key="ray", label="Illustrative ray", component="path_tracing", color="accent"),))
            store = SceneStore.create(args.data_dir, operation)
            responses = [mock_content(operation, sid) for sid in store.scene_ids]
            if args.failure_middle:
                provider = MockAIProvider([responses[0], responses[1], ProviderTimeoutError()])
                first = run_scenes(store, lambda *_: provider)
                replacement = run_scenes(store, lambda *_: MockAIProvider([responses[2]]), scene_id="scene-03", regenerate=True)
                provider = MockAIProvider(responses[3:])
                final = run_scenes(store, lambda *_: provider)
                output = {**final, "initial_failure": first, "replacement": replacement}
            else:
                provider = MockAIProvider(responses)
                output = run_scenes(store, lambda *_: provider)
        else:
            store = SceneStore(args.execution_dir) if args.execution_dir else None
            live = args.command == "scene-generate" and args.live
            if live and args.provider != "openai":
                raise VisualCompositionInputError()
            if store:
                operation = store.operation
                if (args.model is not None and args.model != operation.model
                        or args.max_output_tokens is not None and args.max_output_tokens != operation.max_output_tokens
                        or args.context_file is not None):
                    raise VisualCompositionInputError()
            else:
                if getattr(args, "example", None):
                    request, _ = demo_inputs(scene_count=args.scenes)
                else:
                    request = load_inputs(args.workspace, args.data_dir, args.storyboard_file)
                context = {}
                if args.context_file:
                    context = json.loads(args.context_file.read_text("utf-8"))
                    if not isinstance(context, dict) or set(context) - {"recurring_objects", "continuity_requirements"}:
                        raise VisualCompositionInputError()
                operation = SceneOperation(request=request, mode="live" if live else "mock",
                                           model=args.model or "gpt-6.1-terra", max_output_tokens=4096 if args.max_output_tokens is None else args.max_output_tokens,
                                           spending_ledger_path=str(args.ledger.resolve()) if live else None, **context)
            if args.scene_id is not None and args.scene_id not in [s.scene_id for s in operation.request.storyboard.storyboard.scenes]:
                raise VisualCompositionInputError()
            recovery = getattr(args, "recover_text_fit", False)
            if recovery and (store is None or args.scene_id is None or not store.recovery_plan(args.scene_id)["eligible"]):
                raise VisualCompositionInputError()
            planning = args.command == "scene-plan" or not (live or getattr(args, "mock", False))
            if planning:
                targets = [args.scene_id] if args.scene_id else (
                    [scene["scene_id"] for scene in store.inspect()["scenes"] if scene["status"] != "completed"] if store else None)
                output = {"mode": "dry_run", **plan_scenes(operation, targets)}
                if store:
                    output["budget"]["max_calls_per_workflow"] = store.inspect()["maximum_attempted_calls"]
                if recovery:
                    output["text_fit_recovery"] = store.recovery_plan(args.scene_id)
                    output["budget"]["max_calls_per_workflow"] = output["text_fit_recovery"]["recovery_call_limit"]
            else:
                if args.regenerate and (store is None or args.scene_id is None):
                    raise VisualCompositionInputError()
                if live != (operation.mode == "live"):
                    raise VisualCompositionInputError()
                if live:
                    if Path(operation.spending_ledger_path).resolve() == args.workspace.resolve():
                        raise VisualCompositionInputError()
                    verify_saved_context(operation, args.workspace, args.data_dir)
                    # Capability/pricing validation before any writes or key reads.
                    settings = OpenAISettings(model=operation.model, max_output_tokens=operation.max_output_tokens)
                    OpenAIProvider(budget_workflow_id=operation.execution_id, settings=settings)
                    def factory(op, limits):
                        ledger = SpendingLedger(Path(op.spending_ledger_path), limits=limits)
                        return OpenAIProvider(budget_workflow_id=op.execution_id, settings=settings, ledger=ledger,
                                              client=client_factory() if client_factory else None, allow_live=True)
                else:
                    if not operation.request.context.input_is_synthetic:
                        raise VisualCompositionInputError()
                    remaining = [args.scene_id] if args.scene_id else [s.scene_id for s in operation.request.storyboard.storyboard.scenes
                                                                      if store is None or s.scene_id not in {r.scene.scene_id for r in store.selected()}]
                    provider = MockAIProvider([mock_content(operation, sid) for sid in remaining])
                    def factory(*_):
                        return provider
                store = store or SceneStore.create(args.data_dir, operation)
                output = run_scenes(store, factory, scene_id=args.scene_id, regenerate=args.regenerate, recover_text_fit=recovery)
        print(json.dumps(output, indent=2))
        return 1 if output.get("status") in {"failed", "blocked"} else 0
    except (OSError, UnicodeError, ValueError, ValidationError, VisualCompositionInputError):
        print(json.dumps({"error": "VisualCompositionInputError", "message": "Invalid or incompatible scene operation inputs."}))
        return 1
    except (CompositionStorageError, VisualCompositionExecutionError, ProviderError, StoryboardError, NarrationError, StorageError) as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc),
                          "validation_rule_codes": sorted({i.error_type for i in getattr(exc, "issues", ())})}))
        return 1
