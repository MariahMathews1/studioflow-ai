"""Sequential, bounded scene generation and deterministic complete assembly."""

from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
from uuid import uuid4

from studioflow_ai.providers import BudgetLimits, InvalidResponseError, OpenAIProvider, OpenAISettings, ProviderConfigurationError, ProviderError, ValidationIssue
from .agent import VisualCompositionInputError, VisualCompositionResult, combined_simulation
from .catalog import COMPONENTS
from .contracts import VisualElement
from .scene_agent import (CONTINUITY_BYTES, CORRECTIVE_BYTES, SceneCompositionAgent, SceneOperation, SceneRequest, SceneResult,
                          build_scene_request, component_palette, scene_composition, validate_scene_result)
from .scene_store import SceneFailure, SceneStore, read_valid_operation
from .service import VisualCompositionExecutionError, _write, save_result, start_execution
from .validation import outline_from_storyboard, validate_composition
from .warnings import CreativeWarning, creative_warnings


def scene_limits(operation: SceneOperation, regeneration_count: int = 0, recovery_count: int = 0) -> BudgetLimits:
    count = len(operation.request.storyboard.storyboard.scenes)
    if (type(regeneration_count) is not int or not 0 <= regeneration_count <= count
            or type(recovery_count) is not int or recovery_count not in (0, 1)):
        raise VisualCompositionInputError()
    return BudgetLimits(max_calls_per_workflow=count + regeneration_count + recovery_count)


def plan_scenes(operation: SceneOperation, scene_ids=None) -> dict:
    operation = read_valid_operation(operation)
    ids = [scene.scene_id for scene in operation.request.storyboard.storyboard.scenes]
    targets = ids if scene_ids is None else list(scene_ids)
    if len(set(targets)) != len(targets) or any(sid not in ids for sid in targets):
        raise VisualCompositionInputError()
    provider = OpenAIProvider(budget_workflow_id=operation.execution_id,
                              settings=OpenAISettings(model=operation.model, max_output_tokens=operation.max_output_tokens))
    sizes = {name: len(VisualElement.model_validate(entry.example).model_dump_json().encode("utf-8")) for name, entry in COMPONENTS.items()}
    rows = []
    for sid in targets:
        request = build_scene_request(SceneRequest(operation=operation, scene_id=sid))
        # Bound later creative summaries in the actual estimator, including JSON
        # protocol overhead. Unknown previous output cannot inflate this envelope.
        payload = json.loads(request.user_prompt)
        payload["completed_scene_continuity"] = "x" * (2 * CONTINUITY_BYTES)
        payload["previous_validation_feedback"] = "x" * (2 * CORRECTIVE_BYTES)
        request = request.model_copy(update={"user_prompt": json.dumps(payload, ensure_ascii=False, separators=(",", ":"))})
        estimate = provider.estimate(request)
        board = next(scene for scene in operation.request.storyboard.storyboard.scenes if scene.scene_id == sid)
        output_estimate = 2 * ((sum(sizes[beat.component] for beat in board.beats) + 600 + 1) // 2)
        rows.append({"scene_id": sid, "estimated_input_tokens": estimate.input_tokens,
                     "estimated_output_capacity_tokens": output_estimate,
                     "estimated_max_cost_usd": str(estimate.estimated_usd), "capacity_fits": output_estimate <= operation.max_output_tokens})
    total = sum((Decimal(row["estimated_max_cost_usd"]) for row in rows), Decimal(0))
    return {"network_requests": 0, "credentials_read": False, "storage_writes": False,
            "model": operation.model, "max_output_tokens_per_scene": operation.max_output_tokens,
            "budget": scene_limits(operation).model_dump(mode="json"), "zero_automatic_retries": True,
            "estimated_max_cost_usd": str(total), "fits_operation_allowance": total <= Decimal("0.50"),
            "capacity_fits": all(row["capacity_fits"] for row in rows), "scenes": rows,
            "limitations": "Conservative UTF-8 byte input estimates and bounded continuity headroom; not exact tokens or a vendor billing cap. Remaining ledger allowance is checked before every call."}


def continuity_warnings(operation: SceneOperation, results: tuple[SceneResult, ...]) -> list[CreativeWarning]:
    warnings, previous = [], {}
    wanted = {obj.object_key: obj for obj in operation.recurring_objects}
    for result in results:
        elements = {element.element_id: element for element in result.scene.elements}
        for binding in result.object_bindings:
            element, expected = elements[binding.element_id], wanted[binding.object_key]
            signature = element.component.type, component_palette(element.component)
            if (signature[0] != expected.component or signature[1] and expected.color not in signature[1]
                    or binding.object_key in previous and previous[binding.object_key] != signature):
                warnings.append(CreativeWarning(code="visual_continuity_inconsistency", scene_id=result.scene.scene_id,
                                                element_id=element.element_id))
            previous[binding.object_key] = signature
    return warnings


def assemble_scenes(operation: SceneOperation, results: tuple[SceneResult, ...]) -> VisualCompositionResult:
    operation = read_valid_operation(operation)
    ids = [scene.scene_id for scene in operation.request.storyboard.storyboard.scenes]
    if len(results) != len(ids) or {result.scene.scene_id for result in results} != set(ids):
        raise InvalidResponseError(issues=(ValidationIssue(("scenes",), "scene_coverage"),))
    for result in results:
        validate_scene_result(operation, result)
    by_id = {result.scene.scene_id: result for result in results}
    ordered = tuple(by_id[sid] for sid in ids)
    simulated_provider = any(result.provider_is_simulated for result in ordered)
    simulated = combined_simulation(operation.request, simulated_provider)
    data = scene_composition(operation, ordered[0].scene, simulated)
    data["scenes"] = [result.scene.model_dump(mode="json") for result in ordered]
    outline = outline_from_storyboard(operation.request.storyboard.storyboard)
    report = validate_composition(data, outline)
    if not report.ok:
        raise InvalidResponseError(issues=tuple(ValidationIssue(("composition",), code) for code in report.codes))
    request, board = operation.request, operation.request.storyboard.storyboard
    return VisualCompositionResult(
        execution_id=operation.execution_id, generated_at=datetime.now(timezone.utc), project_id=board.project_id,
        workflow_id=board.workflow_id, script_revision=board.script_revision, storyboard_execution_id=request.storyboard.execution_id,
        approval_id=request.approval.approval.id, composition=report.composition, outline=outline,
        provider="scene_sequence", model=operation.model, request_id=None, usage=None,
        provider_is_simulated=simulated_provider, is_simulated=simulated, input_is_synthetic=request.context.input_is_synthetic,
        spending_ledger_path=operation.spending_ledger_path, budget_workflow_id=operation.execution_id if operation.spending_ledger_path else None,
        creative_warnings=(*creative_warnings(report.composition, request), *continuity_warnings(operation, ordered)),
        layout_adjustments=tuple(change for result in ordered for change in result.layout_adjustments),
    )


def assemble_saved(store: SceneStore) -> dict:
    with store.lock():
        latest = store.latest()  # an accepted offline repair completes its failed attempt
        if any(result is None for result in latest.values()):
            # Earlier versions remain inspectable, but a failed replacement must
            # never silently fall back to the older scene in a new assembly.
            raise InvalidResponseError(issues=(ValidationIssue(("scenes",), "scene_coverage"),))
        selected = store.selected()
        result = assemble_scenes(store.operation, selected)
        selected_ids = {scene.scene.scene_id: scene.attempt_id for scene in selected}
        stale = []
        attempts = store.attempts()
        starts = {start.attempt_id: start for _, start, _, _ in attempts}
        chosen = [(start, scene) for _, start, scene, _ in attempts if scene is not None]
        # A repair inherits the continuity context its source attempt was generated with.
        chosen += [(starts[r.source_attempt_id], scene) for _, r, scene in store.repairs(attempts) if scene is not None]
        for start, scene in chosen:
            if scene.attempt_id == selected_ids.get(scene.scene.scene_id):
                if any(aid not in selected_ids.values() for aid in start.previous_attempt_ids):
                    stale.append(CreativeWarning(code="stale_continuity_context", scene_id=scene.scene.scene_id))
        result = result.model_copy(update={"creative_warnings": (*result.creative_warnings, *stale)})
        # New assembly version every time; earlier approved/unapproved copies stay
        # untouched. Reuse the Phase 5.3 renderer export and completion marker.
        directory = start_execution(store.directory / "assemblies" / str(uuid4()), store.operation.request,
                                    kind="scene_assembly", model=store.operation.model,
                                    ledger_path=store.operation.spending_ledger_path, max_output_tokens=None)
        _write(directory / "selection.json", {"attempt_ids": [str(result.attempt_id) for result in selected],
                                             "operation_directory": str(store.directory.resolve()),
                                             "usage_location": "Inspect per-scene attempt results and the authoritative spending ledger; no mixed token total."})
        path = save_result(directory, result)
        return {**store.inspect(), "status": "awaiting_human_review", "result_file": str(path.resolve()),
                "renderer_input": str((directory / "renderer-input.json").resolve()),
                "creative_warnings": [warning.model_dump(mode="json") for warning in result.creative_warnings]}


def run_scenes(store: SceneStore, provider_factory, *, scene_id: str | None = None, regenerate: bool = False,
               recover_text_fit: bool = False) -> dict:
    """Expected provider/validation failures return inspectable partial state.

    Factory receives operation and its bounded call limit. Live factories MUST use
    its recorded ledger path, shared execution UUID and unchanged dollar limits.
    No provider is constructed during dry-run planning.
    """
    if ((regenerate or recover_text_fit) and scene_id is None
            or regenerate and recover_text_fit or scene_id is not None and scene_id not in store.scene_ids):
        raise VisualCompositionInputError()
    targets = [scene_id] if scene_id else store.scene_ids
    with store.lock():
        attempts = store.attempts()
        latest = store.latest()
        pending = []
        for sid in targets:
            history = [row for row in attempts if row[1].scene_id == sid]
            if history and not (regenerate or recover_text_fit):
                if latest[sid] is not None:  # includes an accepted offline repair
                    continue
                return {**store.inspect(), "action_required": "Explicitly regenerate the failed/interrupted scene; no automatic retry."}
            if recover_text_fit:
                if not store.recovery_plan(sid)["eligible"]:
                    raise VisualCompositionInputError()
            elif bool(history) != regenerate or len(history) >= 2:
                raise VisualCompositionInputError()
            pending.append(sid)
        if pending:
            plan = plan_scenes(store.operation, pending)
            if not plan["capacity_fits"] or not plan["fits_operation_allowance"]:
                _write(store.directory / "planning-failures" / f"{uuid4()}.json", plan)
                return {**store.inspect(), "status": "blocked", "plan": plan}
        for sid in pending:
            path, request = store.start(sid, regenerate=regenerate or recover_text_fit, recover_text_fit=recover_text_fit)
            grants = sum(start.regeneration and not start.text_fit_recovery for _, start, _, _ in store.attempts())
            recovery_count = sum(start.text_fit_recovery for _, start, _, _ in store.attempts())
            limits = scene_limits(store.operation, grants, recovery_count)
            agent, unexpected = None, None
            try:
                provider = provider_factory(store.operation, limits)
                if store.operation.mode == "live":
                    if (not isinstance(provider, OpenAIProvider) or provider.ledger is None
                            or provider.budget_workflow_id != store.operation.execution_id
                            or provider.ledger.path.resolve() != Path(store.operation.spending_ledger_path).resolve()
                            or provider.ledger.limits != limits
                            or provider.settings.model != store.operation.model
                            or provider.settings.max_output_tokens != store.operation.max_output_tokens):
                        raise ProviderConfigurationError()
                elif isinstance(provider, OpenAIProvider):
                    raise ProviderConfigurationError()
                agent = SceneCompositionAgent(provider)
                result = agent.run(request)
            except ProviderError as exc:
                if agent is not None and agent.candidate is not None:
                    store.save_candidate(path, agent.candidate, agent.response)
                store.save_error(path, exc, response=agent.response if agent else None)
                return store.inspect()
            except Exception as exc:
                unexpected = exc
            if unexpected is not None:
                _write(path / "scene-failure.json", SceneFailure(error="VisualCompositionExecutionError").model_dump(mode="json"))
                raise VisualCompositionExecutionError(unexpected)
            if agent.candidate is not None:
                store.save_candidate(path, agent.candidate, agent.response)
            store.save_scene(path, result)
    # Do not nest a file lock. A specific scene operation never silently generates
    # any other scene. Complete sequences can export without another provider call.
    if scene_id is None and len(store.selected()) == len(store.scene_ids):
        return assemble_saved(store)
    return store.inspect()
