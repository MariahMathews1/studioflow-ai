"""Explicit, offline repair of a saved schema-valid failed scene candidate (Phase 5.4.2).

Never constructs a provider, reads credentials, opens the spending ledger or
touches an original attempt. The unchanged validator decides acceptance. The
only automatic change is the wording-preserving text-fit layout pass; storyboard
coverage and every other violation are reported as exact requirements that an
explicit human-edited candidate must satisfy.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import ValidationError

from studioflow_ai.models import ContractModel
from studioflow_ai.providers import GenerationResponse, InvalidResponseError
from .agent import VisualCompositionInputError, combined_simulation
from .contracts import SceneComposition
from .scene_agent import SceneContent, SceneResult, scene_board, scene_composition, validate_bindings, validate_scene_result
from .scene_store import (ContentChange, RepairRequirement, SceneRepairRecord, SceneStore, file_sha256, read_model)
from .scene_workflow import scene_limits
from .service import CompositionStorageError, _write
from .text_fit import fit_composition
from .validation import outline_from_storyboard, validate_composition
from .warnings import creative_warnings


REPAIR_POLICY = "offline-repair-v1"
ELEMENT_LIMIT = 12
WRAPPER_KEYS = {"execution_id", "attempt_id", "content", "response_metadata"}


def load_content(path: Path, execution_id: UUID) -> SceneContent:
    """A saved candidate wrapper or bare {elements, object_bindings} JSON."""
    content = None
    try:
        data = json.loads(Path(path).read_text("utf-8"))
        if isinstance(data, dict) and "content" in data:
            if set(data) - WRAPPER_KEYS or data.get("execution_id", str(execution_id)) != str(execution_id):
                raise ValueError("foreign candidate")
            data = data["content"]
        content = SceneContent.model_validate(data)
    except (OSError, UnicodeError, ValueError, ValidationError, TypeError):
        pass
    if content is None:
        raise VisualCompositionInputError()
    return content


def _namespace(scene_id: str, content: SceneContent):
    if len({e.element_id for e in content.elements}) != len(content.elements):
        return None
    names = {e.element_id: f"s{scene_id[-2:]}_e{i:02d}" for i, e in enumerate(content.elements, start=1)}
    scene = SceneComposition(scene_id=scene_id, elements=tuple(
        e.model_copy(update={"element_id": names[e.element_id]}) for e in content.elements))
    bindings = tuple(b.model_copy(update={"element_id": names.get(b.element_id, b.element_id)}) for b in content.object_bindings)
    return scene, bindings, names


def _source(store: SceneStore, scene_id: str, attempts):
    history = [row for row in attempts if row[1].scene_id == scene_id]
    if scene_id not in store.scene_ids or not history:
        raise VisualCompositionInputError()
    path, start, result, failure = history[-1]
    # Only the LATEST attempt, only after a recorded failure with saved typed output.
    if result is not None or failure is None or not (path / "candidate.json").is_file():
        raise VisualCompositionInputError()
    wrapper = read_model(path / "candidate.json", _Wrapper)
    meta = None
    try:
        meta = GenerationResponse.model_validate({**wrapper.response_metadata, "content": ""})
    except (ValidationError, ValueError, TypeError):
        pass
    if meta is None or wrapper.execution_id != store.operation.execution_id or wrapper.attempt_id != start.attempt_id:
        raise CompositionStorageError()
    return path, start, failure, wrapper, meta


class _Wrapper(ContractModel):
    execution_id: UUID
    attempt_id: UUID
    content: SceneContent
    response_metadata: dict


def _requirements(store: SceneStore, scene_id: str, scene: SceneComposition | None, report, binding_ok: bool):
    board = scene_board(store.operation, scene_id)
    count = len(scene.elements) if scene is not None else 0
    free = ELEMENT_LIMIT - count
    rows = []
    for issue in report.issues:
        if issue.code == "text_does_not_fit":
            rows.append(RepairRequirement(rule_code=issue.code, path=issue.path, message=issue.message, element_count=count,
                                          reason="No wording-preserving layout variant passed full validation; shorten or restyle by hand."))
        elif issue.code != "beat_component_missing":
            rows.append(RepairRequirement(rule_code=issue.code, path=issue.path, message=issue.message, element_count=count,
                                          reason="Offline repair never changes this class of violation."))
    if "beat_component_missing" in report.codes and scene is not None:
        # Enumerate exactly the beats the unchanged validator rejected.
        for beat in board.beats:
            if not any(e.component.type == beat.component and any(s.beat_id == beat.beat_id for s in e.animations)
                       for e in scene.elements):
                rows.append(RepairRequirement(
                    rule_code="beat_component_missing", path="scenes.0", beat_id=beat.beat_id, component=beat.component,
                    message=f"{beat.beat_id} needs a {beat.component} element animated in it.",
                    duration_frames=beat.end_frame - beat.start_frame, storyboard_on_screen_text=tuple(beat.on_screen_text),
                    storyboard_visual_description=beat.visual_description, storyboard_motion=beat.motion,
                    claim_ids=tuple(beat.claim_ids), element_count=count,
                    reason=(f"Not repaired automatically: choosing on-screen wording, placement and emphasis is editorial. "
                            f"{free} of {ELEMENT_LIMIT} element slots free" + (
                                "; a human edit must also remove or consolidate an element." if free <= 0 else ".")),
                ))
    if not binding_ok:
        rows.append(RepairRequirement(rule_code="unknown_reference", path="object_bindings", element_count=count,
                                      message="Object bindings must name declared recurring objects and scene elements.",
                                      reason="Offline repair never invents or drops bindings."))
    return tuple(rows)


def _changes(source: SceneContent, edited: SceneContent):
    before = {e.element_id: e.model_dump(mode="json") for e in source.elements}
    after = {e.element_id: e.model_dump(mode="json") for e in edited.elements}
    rows = [ContentChange(change="removed", element_id=k) for k in before if k not in after]
    rows += [ContentChange(change="added", element_id=k) for k in after if k not in before]
    rows += [ContentChange(change="modified", element_id=k, fields=tuple(sorted(f for f in after[k] if after[k][f] != before[k].get(f))))
             for k in after if k in before and after[k] != before[k]]
    if [b.model_dump() for b in source.object_bindings] != [b.model_dump() for b in edited.object_bindings]:
        rows.append(ContentChange(change="modified", element_id="object_bindings"))
    return tuple(rows)


def _strings(element) -> set[str]:
    """Every viewer-visible string: text, labels, titles, captions and axis names."""
    found = set()
    def walk(value, key=""):
        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, "axis" if key == "axes" else k)
        elif isinstance(value, list):
            for v in value:
                walk(v, key)
        elif isinstance(value, str) and key in {"text", "label", "title", "caption", "axis"}:
            found.add(value)
    walk(element.component.model_dump(mode="json"))
    if element.illustrative_label:
        found.add(element.illustrative_label)
    return found


def _review_warnings(store: SceneStore, scene_id: str, source: SceneContent, edited: SceneContent):
    """Human edits are the human's responsibility, but new wording is flagged for fact review."""
    board = scene_board(store.operation, scene_id)
    approved = {t for beat in board.beats for t in beat.on_screen_text}
    approved |= {g.label for beat in board.beats for g in beat.graphic_elements if g.label}
    known = set().union(*(_strings(e) for e in source.elements)) if source.elements else set()
    new = sorted(set().union(*(_strings(e) for e in edited.elements)) - known)
    return tuple(f"new_text_requires_fact_review:{text}" if text not in approved else f"new_text_from_storyboard:{text}"
                 for text in new)


def _accounting(store: SceneStore, attempts) -> dict:
    grants = sum(start.regeneration and not start.text_fit_recovery for _, start, _, _ in attempts)
    recovery = sum(start.text_fit_recovery for _, start, _, _ in attempts)
    ceiling = scene_limits(store.operation, grants, recovery).max_calls_per_workflow
    latest = store.latest()
    pending = [sid for sid in store.scene_ids if sid not in latest]
    return {"provider_attempts_recorded": len(attempts), "call_ceiling": ceiling,
            "remaining_calls_by_attempt_count": ceiling - len(attempts), "pending_scenes": pending,
            "offline_repair_provider_calls": 0,
            "note": ("Each recorded attempt is counted as one provider call; the spending ledger remains authoritative "
                     "and is checked before every live call. Offline repair adds no attempt, ledger entry or reservation.")}


def plan_repair(store: SceneStore, scene_id: str, candidate_file: Path | None = None) -> tuple[dict, dict]:
    """Dry run: returns (report, private payload for saving). Writes nothing."""
    operation = store.operation
    attempts = store.attempts()
    path, start, failure, wrapper, meta = _source(store, scene_id, attempts)
    if any(r.source_attempt_id == start.attempt_id for _, r, result in store.repairs(attempts) if result is not None):
        raise VisualCompositionInputError()  # already accepted; regenerate or edit anew is a new decision
    source = wrapper.content
    edited = load_content(candidate_file, operation.execution_id) if candidate_file is not None else source
    named = _namespace(scene_id, edited)
    simulated = combined_simulation(operation.request, meta.is_simulated)
    outline = outline_from_storyboard(operation.request.storyboard.storyboard)
    outline = outline.model_copy(update={"scenes": tuple(s for s in outline.scenes if s.scene_id == scene_id)})
    adjustments, repaired, scene, bindings = (), edited, None, ()
    if named is None:
        before = after = None
        codes_before = codes_after = ("duplicate_id",)
        requirements = (RepairRequirement(rule_code="duplicate_id", path="elements", message="Element IDs must be unique.",
                                          element_count=len(edited.elements), reason="Rename by hand."),)
        binding_ok = False
    else:
        scene, bindings, names = named
        data = scene_composition(operation, scene, simulated)
        before = validate_composition(data, outline)
        after, adjustments = fit_composition(data, outline, policy=REPAIR_POLICY)
        if after.composition is not None:
            scene = after.composition.scenes[0]
            local = {v: k for k, v in names.items()}
            repaired = edited.model_copy(update={"elements": tuple(
                e.model_copy(update={"element_id": local[e.element_id]}) for e in scene.elements)})
        binding_ok = True
        try:
            validate_bindings(operation, scene, bindings)
        except InvalidResponseError:
            binding_ok = False
        codes_before, codes_after = tuple(before.codes), tuple(after.codes)
        requirements = _requirements(store, scene_id, scene, after, binding_ok)
    status = "validated" if after is not None and after.ok and binding_ok else "requires_human_edit"
    origin = "human_edit" if candidate_file is not None else "source_candidate"
    report = {
        "mode": "dry_run", "network_requests": 0, "provider_calls": 0, "credentials_read": False, "ledger_opened": False,
        "execution_id": str(operation.execution_id), "scene_id": scene_id, "policy": REPAIR_POLICY,
        "source_attempt": {"attempt_id": str(start.attempt_id), "directory": str(path.resolve()),
                           "failure_codes": list(failure.validation_rule_codes), "candidate_sha256": file_sha256(path / "candidate.json"),
                           "provider": meta.provider, "model": meta.model, "request_id": meta.request_id},
        "origin": origin, "candidate_file": str(Path(candidate_file).resolve()) if candidate_file is not None else None,
        "before": {"codes": list(codes_before), "issues": [] if before is None else
                   [{"code": i.code, "path": i.path, "message": i.message} for i in before.issues]},
        "layout_adjustments": [a.model_dump(mode="json") for a in adjustments],
        "after": {"codes": list(codes_after), "issues": [] if after is None else
                  [{"code": i.code, "path": i.path, "message": i.message} for i in after.issues]},
        "requirements": [r.model_dump(mode="json") for r in requirements],
        "content_changes": [c.model_dump(mode="json") for c in _changes(source, edited)] if candidate_file else [],
        "review_warnings": list(_review_warnings(store, scene_id, source, edited)) if candidate_file else [],
        "status": status, "accounting": _accounting(store, attempts),
        "human_review_status": "pending", "publication_status": "not_authorized",
    }
    private = {"source_path": path, "start": start, "failure": failure, "meta": meta, "repaired": repaired,
               "scene": scene, "bindings": bindings, "adjustments": adjustments, "simulated": simulated,
               "composition": None if after is None else after.composition, "requirements": requirements,
               "human_bytes": Path(candidate_file).read_bytes() if candidate_file is not None else None}
    return report, private


def _private_write(path: Path, payload: dict) -> None:
    failed = False
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
    except OSError:
        failed = True
    if failed:
        raise CompositionStorageError()


def save_repair(store: SceneStore, scene_id: str, candidate_file: Path | None = None, *, accept: bool = False) -> dict:
    """Persist a new versioned repair; with accept, only a fully validated one."""
    operation = store.operation
    with store.lock():
        report, private = plan_repair(store, scene_id, candidate_file)
        if accept and report["status"] != "validated":
            return {**report, "mode": "accept", "accepted": False, "storage_writes": False,
                    "action_required": "Not accepted: every requirement must be met by a human-edited --candidate-file."}
        rows = store.repairs()
        repair_id = uuid4()
        final = store.directory / "repairs" / f"{len(rows) + 1:04d}-{repair_id}"
        # Staged then renamed into place: a crash never leaves a partial version.
        directory = store.directory / "repairs" / f".staging-{repair_id}"
        try:
            directory.mkdir(parents=True, exist_ok=False)
        except OSError:
            raise CompositionStorageError() from None
        _private_write(directory / "candidate.json", {"execution_id": str(operation.execution_id), "repair_id": str(repair_id),
                                                      "content": private["repaired"].model_dump(mode="json")})
        human_sha = None
        if private["human_bytes"] is not None:
            failed = False
            try:
                fd = os.open(directory / "human-edit-input.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as handle:
                    handle.write(private["human_bytes"])
            except OSError:
                failed = True
            if failed:
                raise CompositionStorageError()
            human_sha = file_sha256(directory / "human-edit-input.json")
        start, meta = private["start"], private["meta"]
        if accept:
            composition = private["composition"]
            result = SceneResult(
                execution_id=operation.execution_id, attempt_id=repair_id, generated_at=datetime.now(timezone.utc),
                project_id=operation.request.context.script.project_id, identity=composition.identity,
                script_revision=operation.request.context.script.revision, segment_id=scene_board(operation, scene_id).segment_id,
                scene=private["scene"], object_bindings=private["bindings"], provider=meta.provider, model=meta.model,
                request_id=meta.request_id, usage=None, provider_is_simulated=meta.is_simulated,
                is_simulated=private["simulated"], input_is_synthetic=operation.request.context.input_is_synthetic,
                budget_workflow_id=operation.execution_id if operation.spending_ledger_path else None,
                creative_warnings=creative_warnings(composition, operation.request),
                layout_adjustments=private["adjustments"], repaired_from_attempt_id=start.attempt_id,
                repair_method="human_edit" if candidate_file is not None else "offline_layout")
            # Same full check as provider results, before anything is accepted.
            validate_scene_result(operation, result)
            _write(directory / "result.json", result.model_dump(mode="json"))
        record = SceneRepairRecord(
            repair_id=repair_id, sequence=len(rows) + 1, execution_id=operation.execution_id, scene_id=scene_id,
            created_at=datetime.now(timezone.utc), source_attempt_id=start.attempt_id,
            source_candidate_sha256=report["source_attempt"]["candidate_sha256"],
            source_failure_codes=tuple(private["failure"].validation_rule_codes),
            origin=report["origin"], human_edit_sha256=human_sha, candidate_sha256=file_sha256(directory / "candidate.json"),
            before_codes=tuple(report["before"]["codes"]), after_codes=tuple(report["after"]["codes"]),
            layout_adjustments=private["adjustments"], content_changes=tuple(ContentChange(**c) for c in report["content_changes"]),
            requirements=private["requirements"], review_warnings=tuple(report["review_warnings"]),
            status=report["status"], accepted=accept)
        _write(directory / "repair.json", record.model_dump(mode="json"))
        try:
            directory.rename(final)
        except OSError:
            raise CompositionStorageError() from None
        directory = final
    store.repairs()  # re-verify the complete repair history after writing
    return {**report, "mode": "accept" if accept else "save", "accepted": accept, "storage_writes": True,
            "repair_id": str(repair_id), "repair_directory": str(directory.resolve()),
            "accounting": _accounting(store, store.attempts()), "execution": store.inspect()}
