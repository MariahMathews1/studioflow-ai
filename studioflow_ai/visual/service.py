"""Read-only saved-input loading and append-only composition execution artifacts."""

from datetime import datetime, timezone
import json
from pathlib import Path

from pydantic import ValidationError

from studioflow_ai.narration.approval import find_approval
from studioflow_ai.storage import WorkspaceRepository
from studioflow_ai.storyboard.service import load_inputs as load_storyboard_inputs, load_result as load_storyboard
from studioflow_ai.providers import GenerationRequest, OpenAIProvider, OpenAISettings, ProviderError
from studioflow_ai.visual.catalog import COMPONENTS
from .agent import MAX_OUTPUT_TOKENS, VisualCompositionInputError, VisualCompositionRequest, VisualCompositionResult, combined_simulation
from .contracts import VisualElement
from .validation import outline_from_storyboard


class CompositionStorageError(Exception):
    def __init__(self) -> None:
        super().__init__("Visual composition artifacts are missing, invalid, conflicting, or could not be saved.")


class VisualCompositionExecutionError(RuntimeError):
    """Safe public message; original exception is private, opt-in debug context."""
    def __init__(self, error: Exception) -> None:
        self.debug_exception = error
        super().__init__("Unexpected visual composition execution error; no validated result was saved.")


def run_recorded(agent, request, execution: Path, *, ledger_path: str | None = None, observed=None):
    unexpected = None
    try:
        return agent.run(request, spending_ledger_path=ledger_path)
    except ProviderError as exc:
        save_failure(execution, exc, response=observed.response if observed else None)
        raise
    except Exception as exc:
        unexpected = exc
    # Never serialize private exception details or convert a programming error to
    # a successful/ordinary provider outcome. Preserve explicit private debug access.
    _write(execution / "failure.json", {"execution_id": execution.name,
                                       "error": "VisualCompositionExecutionError", "automatic_retries": 0})
    raise VisualCompositionExecutionError(unexpected)


def load_inputs(workspace: Path, data_dir: Path, storyboard_file: Path) -> VisualCompositionRequest:
    saved = load_storyboard(storyboard_file)
    board = saved.storyboard
    with WorkspaceRepository(workspace, create=False) as repository:
        inputs = load_storyboard_inputs(repository, data_dir, workflow_id=board.workflow_id,
                                       script_id=board.script_id, revision=board.script_revision,
                                       narration_fingerprint=board.narration_fingerprint)
    approval = find_approval(data_dir, inputs.run, inputs.script)
    request = None
    try:
        request = VisualCompositionRequest(
            storyboard=saved, approval=approval,
            context=inputs.request(storyboard_id=board.id, execution_id=saved.execution_id, style=board.style),
        )
    except (ValidationError, ValueError):
        pass
    if request is None:
        raise VisualCompositionInputError()
    return request


def capacity_report(request: VisualCompositionRequest, generation: GenerationRequest) -> dict:
    # Indicative output sizing, not a tokenizer or vendor guarantee. Include defaults
    # because strict output requires them. One requested component per beat is only
    # a minimum; 2x leaves room for supporting elements, labels and creative layout.
    sizes = {name: len(VisualElement.model_validate(entry.example).model_dump_json().encode("utf-8"))
             for name, entry in COMPONENTS.items()}
    minimum_bytes = sum(sizes[beat.component] for scene in request.storyboard.storyboard.scenes for beat in scene.beats)
    minimum_tokens = (minimum_bytes + 600 + 1) // 2
    creative_tokens = minimum_tokens * 2
    estimate = None
    failure = None
    try:
        estimate = OpenAIProvider(budget_workflow_id=request.execution_id,
                                  settings=OpenAISettings(model=generation.model or "gpt-6.1-terra",
                                                          max_output_tokens=MAX_OUTPUT_TOKENS)).estimate(generation)
    except ProviderError as exc:
        failure = type(exc).__name__
    fits = estimate is not None and creative_tokens <= MAX_OUTPUT_TOKENS
    return {
        "scene_count": len(request.storyboard.storyboard.scenes),
        "required_component_output_estimate_tokens": minimum_tokens,
        "with_supporting_elements_estimate_tokens": creative_tokens,
        "output_estimate_method": "UTF-8 bytes / 2 plus envelope; 2x creative allowance. Indicative, not exact tokenization.",
        "input_tokens_estimate": estimate.input_tokens if estimate else None,
        "estimated_max_cost_usd": str(estimate.estimated_usd) if estimate else None,
        "max_output_tokens": MAX_OUTPUT_TOKENS, "fits_single_request": fits,
        "limitation": failure if failure else None,
        "recommendation": ("One bounded attempt; complex output may still exceed the cap."
                           if fits else "Configuration exceeds conservative one-request capacity. Recommend a separately bounded scene-by-scene approach; not implemented here."),
    }


def root_directory(data_dir: Path, request: VisualCompositionRequest, *, demo: bool) -> Path:
    board = request.storyboard.storyboard
    return (Path(data_dir) / "visual-compositions" / ("demos" if demo else str(board.project_id)) / str(board.id))


def _write(path: Path, payload: dict) -> None:
    failed = False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    except (OSError, ValueError):
        failed = True
    if failed:
        raise CompositionStorageError()


def start_execution(directory: Path, request: VisualCompositionRequest, *, kind: str, model: str,
                    ledger_path: str | None, max_output_tokens: int | None = MAX_OUTPUT_TOKENS) -> Path:
    execution = directory / str(request.execution_id)
    _write(execution / "request.json", request.model_dump(mode="json"))
    _write(execution / "execution.json", {
        "execution_id": str(request.execution_id), "kind": kind, "model": model,
        "started_at": datetime.now(timezone.utc).isoformat(), "automatic_retries": 0,
        "max_output_tokens": max_output_tokens, "spending_ledger_path": ledger_path,
        "budget_workflow_id": str(request.execution_id) if ledger_path else None,
    })
    return execution


def save_result(execution: Path, result: VisualCompositionResult) -> Path:
    validated = None
    try:
        validated = VisualCompositionResult.model_validate_json(result.model_dump_json())
        if str(validated.execution_id) != execution.name:
            validated = None
    except (ValueError, ValidationError):
        pass
    if validated is None:
        raise CompositionStorageError()
    result = validated
    _write(execution / "composition.json", result.composition.model_dump(mode="json"))
    _write(execution / "outline.json", result.outline.model_dump(mode="json"))
    _write(execution / "renderer-input.json", {"composition": result.composition.model_dump(mode="json"),
                                             "outline": result.outline.model_dump(mode="json"),
                                             "showGuides": False, "showTimeline": True})
    # Completion marker last; incomplete export is never presented as completed.
    _write(execution / "result.json", result.model_dump(mode="json"))
    return execution / "result.json"


def load_result(path: Path) -> VisualCompositionResult:
    result = None
    try:
        result = VisualCompositionResult.model_validate_json(path.read_text("utf-8"))
        request = VisualCompositionRequest.model_validate_json((path.parent / "request.json").read_text("utf-8"))
        execution = json.loads((path.parent / "execution.json").read_text("utf-8"))
        board = request.storyboard.storyboard
        if (result.execution_id, result.project_id, result.workflow_id, result.script_revision,
            result.storyboard_execution_id, result.approval_id) != (
            request.execution_id, board.project_id, board.workflow_id, board.script_revision,
            request.storyboard.execution_id, request.approval.approval.id,
        ) or result.outline != outline_from_storyboard(board) or path.parent.name != str(result.execution_id):
            result = None
        if result is not None:
            if (execution.get("execution_id"), execution.get("spending_ledger_path"), execution.get("budget_workflow_id")) != (
                str(result.execution_id), result.spending_ledger_path,
                str(result.budget_workflow_id) if result.budget_workflow_id else None,
            ):
                result = None
        if result is not None:
            expected = combined_simulation(request, result.provider_is_simulated)
            if result.is_simulated != expected or result.input_is_synthetic != request.context.input_is_synthetic:
                result = None
    except (OSError, UnicodeError, ValidationError, ValueError, AttributeError):
        result = None
    if result is None:
        raise CompositionStorageError()
    return result


def save_failure(execution: Path, exc: ProviderError, *, response=None) -> None:
    # Only fixed codes, not validation paths/messages derived from untrusted keys.
    codes = sorted({issue.error_type for issue in getattr(exc, "issues", ())})
    _write(execution / "failure.json", {
        "execution_id": execution.name, "error": type(exc).__name__, "message": str(exc),
        "validation_rule_codes": codes, "automatic_retries": 0,
        "diagnostics": [d.model_dump(mode="json") for d in getattr(exc, "text_fit_diagnostics", ())],
        "layout_adjustments": [change.model_dump(mode="json") for change in getattr(exc, "layout_adjustments", ())],
        "response_metadata": ({"provider": response.provider, "model": response.model,
                               "request_id": response.request_id, "usage": response.usage.model_dump(mode="json") if response.usage else None,
                               "is_simulated": response.is_simulated, "status": response.status} if response else None),
    })
