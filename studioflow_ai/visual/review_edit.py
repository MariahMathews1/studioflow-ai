"""Versioned, offline review edits of a completed visual composition (Phase 5.5C).

A review revision is a new, append-only version built on a completed scene
assembly, or on an earlier revision. It never rewrites an attempt, repair,
assembly, prepared production or render. Every edit is an explicit, reasoned
operation on one element of one scene. The whole revised composition must pass
the Python validator and the renderer's TypeScript validator before anything is
written. The revision records:

- the source checksums;
- the exact edit input bytes;
- per-scene changes and new-text review flags.

Loading re-derives the revision from its base and recorded edits, so any
tampering is detected. Human visual approval is a separate record that never
authorises publication.

No provider is constructed, no credential is read and the spending ledger is
never opened.
"""

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from typing import Literal, Self
from uuid import UUID, uuid4

from pydantic import AwareDatetime, Field, JsonValue, ValidationError, model_validator

from studioflow_ai.models import ContractModel
from .agent import VisualCompositionRequest
from .scene_agent import scene_board
from .scene_repair import _strings
from .scene_store import ContentChange, SceneStore, file_sha256, read_model
from .service import CompositionStorageError, _write, load_result, save_result, start_execution
from .validation import validate_composition
from .warnings import COMPUTED_CODES, creative_warnings

EDIT_SCHEMA = "studioflow.review-edit.v1"
REVISIONS = "review-revisions"
ELEMENT_LIMIT = 12
EDITABLE_ROOTS = {"layer", "box", "component", "animations", "claim_ids", "illustrative_label"}
Sha256Hex = Field(pattern=r"^[0-9a-f]{64}$")


class ReviewEditError(ValueError):
    """An edit that cannot be applied or accepted; nothing was written."""

    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


class EditOperation(ContractModel):
    op: Literal["set", "add_element", "remove_element"]
    element_id: str = Field(pattern=r"^s\d{2}_e\d{2}$")
    path: str | None = Field(default=None, max_length=160)
    value: JsonValue = None
    reason: str = Field(min_length=8, max_length=500)
    issue: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def check_shape(self) -> Self:
        if self.op == "set" and not self.path:
            raise ValueError("set needs a path")
        if self.op == "add_element" and (self.path is not None or not isinstance(self.value, dict)):
            raise ValueError("add_element needs a full element value and no path")
        if self.op == "remove_element" and (self.path is not None or self.value is not None):
            raise ValueError("remove_element takes no path or value")
        return self


class SceneEdit(ContractModel):
    scene_id: str = Field(pattern=r"^scene-\d{2}$")
    operations: tuple[EditOperation, ...] = Field(min_length=1, max_length=40)


class ReviewEditInput(ContractModel):
    edit_schema: Literal["studioflow.review-edit.v1"]
    base_result_sha256: str = Sha256Hex
    summary: str = Field(min_length=8, max_length=1000)
    scenes: tuple[SceneEdit, ...] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def unique_scenes(self) -> Self:
        if len({s.scene_id for s in self.scenes}) != len(self.scenes):
            raise ValueError("each scene may appear once")
        return self


class SceneRevision(ContractModel):
    scene_id: str
    source_scene_sha256: str = Sha256Hex
    revised_scene_sha256: str = Sha256Hex
    content_changes: tuple[ContentChange, ...]
    issues: tuple[str, ...] = ()
    review_warnings: tuple[str, ...] = ()


class ReviewRevisionRecord(ContractModel):
    revision_schema: Literal["studioflow.review-revision.v1"] = "studioflow.review-revision.v1"
    revision_id: UUID
    sequence: int = Field(ge=1)
    execution_id: UUID
    project_id: UUID
    created_at: AwareDatetime
    base_kind: Literal["scene_assembly", "review_revision"]
    base_result: str
    base_result_sha256: str = Sha256Hex
    base_composition_sha256: str = Sha256Hex
    base_revision_id: UUID | None = None
    edit_input_sha256: str = Sha256Hex
    summary: str
    scenes: tuple[SceneRevision, ...]
    unchanged_scene_ids: tuple[str, ...]
    composition_sha256: str = Sha256Hex
    outline_sha256: str = Sha256Hex
    python_validation: Literal["passed"] = "passed"
    typescript_validation: Literal["passed"] = "passed"
    typescript_validator: str
    provider_calls: Literal[0] = 0
    human_visual_review: Literal["pending"] = "pending"
    publication_status: Literal["not_authorized"] = "not_authorized"

    @model_validator(mode="after")
    def check_base(self) -> Self:
        if (self.base_kind == "review_revision") != (self.base_revision_id is not None):
            raise ValueError("inconsistent base")
        return self


class VisualApproval(ContractModel):
    """The owner's visual sign-off of one exact revision. Never publication authority."""
    approval_schema: Literal["studioflow.visual-approval.v1"] = "studioflow.visual-approval.v1"
    revision_id: UUID
    composition_sha256: str = Sha256Hex
    approved_by: str = Field(min_length=1, max_length=120)
    approved_at: AwareDatetime
    notes: str = Field(default="", max_length=2000)
    scope: Literal["visual_only"] = "visual_only"
    publication_status: Literal["not_authorized"] = "not_authorized"


def canonical_sha(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


# ---------------------------------------------------------------- applying edits

def _walk(element: dict, path: str):
    parts = path.split(".")
    if parts[0] not in EDITABLE_ROOTS:
        raise ReviewEditError("path_not_editable", f"{path} is not an editable element field")
    node = element
    for part in parts[:-1]:
        node = _step(node, part, path)
    last = parts[-1]
    if isinstance(node, list):
        if not last.isdigit() or int(last) >= len(node):
            raise ReviewEditError("unknown_path", f"{path} does not exist")
        return node, int(last)
    if not isinstance(node, dict) or last not in node:
        raise ReviewEditError("unknown_path", f"{path} does not exist (edits never add new fields)")
    return node, last


def _step(node, part: str, path: str):
    if isinstance(node, list) and part.isdigit() and int(part) < len(node):
        return node[int(part)]
    if isinstance(node, dict) and part in node:
        return node[part]
    raise ReviewEditError("unknown_path", f"{path} does not exist")


def apply_scene_edit(scene: dict, edit: SceneEdit) -> dict:
    """Pure: returns the edited scene JSON. Operations apply in order."""
    scene = deepcopy(scene)
    elements = scene["elements"]
    prefix = f"s{edit.scene_id[-2:]}_"
    for op in edit.operations:
        if not op.element_id.startswith(prefix):
            raise ReviewEditError("foreign_element", f"{op.element_id} does not belong to {edit.scene_id}")
        index = next((i for i, e in enumerate(elements) if e["element_id"] == op.element_id), None)
        if op.op == "add_element":
            if index is not None:
                raise ReviewEditError("duplicate_id", f"{op.element_id} already exists")
            if op.value.get("element_id") != op.element_id:
                raise ReviewEditError("element_id_mismatch", "an added element must carry its own element_id")
            elements.append(deepcopy(op.value))
            continue
        if index is None:
            raise ReviewEditError("unknown_element", f"{op.element_id} is not in {edit.scene_id}")
        if op.op == "remove_element":
            elements.pop(index)
            continue
        node, key = _walk(elements[index], op.path)
        node[key] = deepcopy(op.value)
    if len(elements) > ELEMENT_LIMIT:
        raise ReviewEditError("element_limit", f"{edit.scene_id} would have {len(elements)} elements (limit {ELEMENT_LIMIT})")
    return scene


def apply_edits(composition: dict, edits: ReviewEditInput) -> dict:
    revised = deepcopy(composition)
    index = {scene["scene_id"]: i for i, scene in enumerate(revised["scenes"])}
    for edit in edits.scenes:
        if edit.scene_id not in index:
            raise ReviewEditError("unknown_scene", f"{edit.scene_id} is not in the composition")
        revised["scenes"][index[edit.scene_id]] = apply_scene_edit(revised["scenes"][index[edit.scene_id]], edit)
    return revised


def _changes(before: dict, after: dict) -> tuple[ContentChange, ...]:
    old = {e["element_id"]: e for e in before["elements"]}
    new = {e["element_id"]: e for e in after["elements"]}
    rows = [ContentChange(change="removed", element_id=k) for k in old if k not in new]
    rows += [ContentChange(change="added", element_id=k) for k in new if k not in old]
    rows += [ContentChange(change="modified", element_id=k, fields=tuple(sorted(f for f in new[k] if new[k][f] != old[k].get(f))))
             for k in new if k in old and new[k] != old[k]]
    return tuple(rows)


def _visible(scene: dict) -> set[str]:
    from .contracts import SceneComposition
    return set().union(*(_strings(e) for e in SceneComposition.model_validate(scene).elements))


# ---------------------------------------------------------------- TypeScript validation

def run_typescript_validation(composition: dict, outline: dict, renderer_dir: Path = Path("renderer")) -> dict:
    """The renderer's own validator and pre-render preparation, via the declared vitest
    dev dependency (no new tooling). Any failure to run counts as not passing."""
    npx = shutil.which("npx")
    if npx is None:
        return {"ok": False, "error": "npx (Node 22) is not available"}
    with TemporaryDirectory() as tmp:
        source, target = Path(tmp) / "input.json", Path(tmp) / "output.json"
        source.write_text(json.dumps({"composition": composition, "outline": outline}), encoding="utf-8")
        env = {**os.environ, "STUDIOFLOW_VALIDATE_INPUT": str(source), "STUDIOFLOW_VALIDATE_OUTPUT": str(target)}
        try:
            completed = subprocess.run([npx, "vitest", "run", "tests/externalValidation.test.ts"], cwd=renderer_dir,
                                       env=env, capture_output=True, text=True, timeout=600)
        except (OSError, subprocess.TimeoutExpired):
            return {"ok": False, "error": "the renderer validator could not be run"}
        if completed.returncode != 0 or not target.exists():
            return {"ok": False, "error": "the renderer validator did not complete", "exit_code": completed.returncode}
        report = json.loads(target.read_text("utf-8"))
    return report


# ---------------------------------------------------------------- bases and revisions

def _operation_dir(result_file: Path) -> tuple[str, Path]:
    execution_dir = result_file.parent
    if execution_dir.parent.parent.name == "assemblies":
        return "scene_assembly", execution_dir.parent.parent.parent
    if execution_dir.parent.parent.name == REVISIONS:
        return "review_revision", execution_dir.parent.parent.parent
    raise ReviewEditError("unsupported_base", "only scene assemblies and their review revisions can be edited")


def _exports_match(result_file: Path, result) -> bool:
    directory = result_file.parent
    composition, outline = result.composition.model_dump(mode="json"), result.outline.model_dump(mode="json")
    try:
        exported = json.loads((directory / "renderer-input.json").read_text("utf-8"))
        return (exported.get("composition") == composition and exported.get("outline") == outline
                and json.loads((directory / "composition.json").read_text("utf-8")) == composition
                and json.loads((directory / "outline.json").read_text("utf-8")) == outline)
    except (OSError, ValueError, AttributeError):
        return False


def _bound_elements(store: SceneStore, selection: list[str]) -> set[str]:
    attempts = store.attempts()
    results = {str(r.attempt_id): r for _, _, r, _ in attempts if r is not None}
    results.update({str(r.attempt_id): r for _, _, r in store.repairs(attempts) if r is not None})
    return {b.element_id for aid in selection if aid in results for b in results[aid].object_bindings}


def verify_base(result_file: Path) -> dict:
    """A completed, current, intact assembly, or an intact revision chain on one."""
    result_file = Path(result_file).resolve()
    kind, operation_dir = _operation_dir(result_file)
    try:
        result = load_result(result_file)
        store = SceneStore(operation_dir)
        info = store.inspect()
    except CompositionStorageError:
        raise ReviewEditError("integrity", "the base result or its operation history failed integrity checks") from None
    if not _exports_match(result_file, result) or result.validation_status != "passed":
        raise ReviewEditError("integrity", "the base exports differ from its validated result")
    chain: list[str] = []
    if kind == "scene_assembly":
        assembly = result_file
        if str(assembly) not in info["current_assemblies"] or info["status"] != "awaiting_human_review":
            raise ReviewEditError("stale_base", "the assembly is stale or its scene operation is incomplete")
        selection = json.loads((result_file.parent / "selection.json").read_text("utf-8"))["attempt_ids"]
        record = None
    else:
        record, parent = verify_revision(result_file)
        assembly, selection, chain = parent["assembly"], parent["selection"], [*parent["chain"], str(record.revision_id)]
    return {"kind": kind, "result_file": result_file, "result": result, "operation_dir": operation_dir, "store": store,
            "assembly": assembly, "selection": selection, "chain": chain, "record": record,
            "result_sha256": file_sha256(result_file), "bound_elements": _bound_elements(store, selection)}


def _revision_dirs(operation_dir: Path) -> list[Path]:
    return sorted(p for p in (operation_dir / REVISIONS).glob("[0-9]*") if p.is_dir())


def verify_revision(result_file: Path) -> tuple[ReviewRevisionRecord, dict]:
    """Re-derives the revision from its verified base and recorded edit input."""
    result_file = Path(result_file).resolve()
    revision_dir = result_file.parent.parent
    operation_dir = revision_dir.parent.parent
    try:
        record = read_model(revision_dir / "revision.json", ReviewRevisionRecord)
        raw = (revision_dir / "edit-input.json").read_bytes()
        edits = ReviewEditInput.model_validate_json(raw)
        result = load_result(result_file)
    except (CompositionStorageError, OSError, ValidationError, ValueError):
        raise ReviewEditError("integrity", "the review revision is missing, incomplete or modified") from None
    names = [p.name for p in _revision_dirs(operation_dir)]
    if (revision_dir.name != f"{record.sequence:04d}-{record.revision_id}" or names[record.sequence - 1:record.sequence] != [revision_dir.name]
            or result_file.parent.name != str(record.execution_id) or result.execution_id != record.execution_id
            or hashlib.sha256(raw).hexdigest() != record.edit_input_sha256
            or edits.base_result_sha256 != record.base_result_sha256):
        raise ReviewEditError("integrity", "the review revision record does not match its files")
    base_file = (operation_dir / record.base_result).resolve()
    if not base_file.is_relative_to(operation_dir.resolve()) or not base_file.is_file() or file_sha256(base_file) != record.base_result_sha256:
        raise ReviewEditError("integrity", "the revision's base result is missing or modified")
    base = verify_base(base_file)
    if base["kind"] != record.base_kind or (base["record"] is not None and (
            base["record"].revision_id != record.base_revision_id or base["record"].sequence >= record.sequence)):
        raise ReviewEditError("integrity", "the revision's base does not match its record")
    base_composition = base["result"].composition.model_dump(mode="json")
    revised = apply_edits(base_composition, edits)
    composition = result.composition.model_dump(mode="json")
    if (revised != composition or canonical_sha(composition) != record.composition_sha256
            or canonical_sha(base_composition) != record.base_composition_sha256
            or not _exports_match(result_file, result) or not validate_composition(composition, result.outline).ok):
        raise ReviewEditError("integrity", "the revised composition does not reproduce from its base and edits")
    return record, base


def visual_approval(revision_dir: Path, record: ReviewRevisionRecord) -> VisualApproval | None:
    path = revision_dir / "visual-approval.json"
    if not path.exists():
        return None
    approval = read_model(path, VisualApproval)
    if approval.revision_id != record.revision_id or approval.composition_sha256 != record.composition_sha256:
        raise ReviewEditError("integrity", "the visual approval names a different revision")
    return approval


# ---------------------------------------------------------------- plan and accept

def plan_review_edit(base_result: Path, edit_file: Path, *, ts_validator=run_typescript_validation) -> tuple[dict, dict]:
    """Dry run: every check, nothing written."""
    base = verify_base(base_result)
    raw = Path(edit_file).read_bytes()
    try:
        edits = ReviewEditInput.model_validate_json(raw)
    except ValidationError as exc:
        raise ReviewEditError("invalid_edit_input", f"{len(exc.errors())} schema error(s) in the edit file") from None
    if edits.base_result_sha256 != base["result_sha256"]:
        raise ReviewEditError("base_mismatch", "the edit file names a different base result (sha256)")
    result = base["result"]
    source = result.composition.model_dump(mode="json")
    revised = apply_edits(source, edits)
    outline = result.outline.model_dump(mode="json")
    operation = base["store"].operation
    by_id = {s["scene_id"]: s for s in source["scenes"]}
    after_by_id = {s["scene_id"]: s for s in revised["scenes"]}
    problems, scene_rows = [], []
    for edit in edits.scenes:
        before, after = by_id[edit.scene_id], after_by_id[edit.scene_id]
        if before == after:
            problems.append(ReviewEditError("no_change", f"{edit.scene_id} is unchanged by its operations"))
        claims = {c for e in before["elements"] for c in e["claim_ids"]} - {c for e in after["elements"] for c in e["claim_ids"]}
        if claims:
            problems.append(ReviewEditError("claim_removed", f"{edit.scene_id} would lose claim links {sorted(claims)}"))
        tags = {e["illustrative_label"] for e in before["elements"] if e["illustrative_label"]}
        if tags - {e["illustrative_label"] for e in after["elements"] if e["illustrative_label"]}:
            problems.append(ReviewEditError("illustrative_label_removed", f"{edit.scene_id} would lose an illustrative/qualification tag"))
        removed = base["bound_elements"] & ({e["element_id"] for e in before["elements"]} - {e["element_id"] for e in after["elements"]})
        if removed:
            problems.append(ReviewEditError("bound_element_removed", f"recurring-object elements {sorted(removed)} cannot be removed"))
        warnings = ()
        try:
            board = scene_board(operation, edit.scene_id)
            approved = {t for beat in board.beats for t in beat.on_screen_text}
            approved |= {g.label for beat in board.beats for g in beat.graphic_elements if g.label}
            new = sorted(_visible(after) - _visible(before))
            warnings = tuple(f"new_text_from_storyboard:{t}" if t in approved else f"new_text_requires_fact_review:{t}" for t in new)
        except (ValidationError, ValueError):
            pass  # the validator below reports the structural problem
        scene_rows.append(SceneRevision(scene_id=edit.scene_id, source_scene_sha256=canonical_sha(before),
                                        revised_scene_sha256=canonical_sha(after), content_changes=_changes(before, after),
                                        issues=tuple(sorted({op.issue for op in edit.operations if op.issue})),
                                        review_warnings=warnings))
    python = validate_composition(revised, result.outline)
    typescript = ts_validator(revised, outline) if python.ok and not problems else {"ok": False, "skipped": "python validation or edit checks failed first"}
    edited = {e.scene_id for e in edits.scenes}
    unchanged = [s["scene_id"] for s in source["scenes"] if s["scene_id"] not in edited]
    identical = all(by_id[sid] == after_by_id[sid] for sid in unchanged)
    status = "validated" if python.ok and typescript.get("ok") is True and not problems and identical else "rejected"
    report = {
        "mode": "dry_run", "network_requests": 0, "provider_calls": 0, "credentials_read": False, "ledger_opened": False,
        "storage_writes": False, "status": status,
        "base": {"kind": base["kind"], "result_file": str(base["result_file"]), "result_sha256": base["result_sha256"],
                 "composition_sha256": canonical_sha(source), "revision_chain": base["chain"]},
        "edit_file": str(Path(edit_file).resolve()), "edit_input_sha256": hashlib.sha256(raw).hexdigest(),
        "summary": edits.summary, "scenes": [row.model_dump(mode="json") for row in scene_rows],
        "unchanged_scene_ids": unchanged, "unchanged_scenes_identical": identical,
        "edit_problems": [{"code": p.code, "message": str(p)} for p in problems],
        "python_validation": {"ok": python.ok, "codes": python.codes,
                              "issues": [{"code": i.code, "path": i.path, "message": i.message} for i in python.issues]},
        "typescript_validation": typescript,
        "composition_sha256": canonical_sha(revised),
        "human_visual_review": "pending", "publication_status": "not_authorized",
    }
    private = {"base": base, "edits": edits, "raw": raw, "revised": revised, "scene_rows": tuple(scene_rows),
               "unchanged": tuple(unchanged), "python": python}
    return report, private


def accept_review_edit(base_result: Path, edit_file: Path, *, ts_validator=run_typescript_validation) -> dict:
    """Writes a new revision only when the dry run fully validates. Append-only."""
    base = verify_base(base_result)
    with base["store"].lock():
        report, private = plan_review_edit(base_result, edit_file, ts_validator=ts_validator)
        if report["status"] != "validated":
            return {**report, "mode": "accept", "accepted": False,
                    "action_required": "Not accepted: fix every edit problem and validation issue, then re-run."}
        result, operation_dir = base["result"], base["operation_dir"]
        revisions = _revision_dirs(operation_dir)
        sequence, revision_id = len(revisions) + 1, uuid4()
        staging = operation_dir / REVISIONS / f".staging-{revision_id}"
        final = operation_dir / REVISIONS / f"{sequence:04d}-{revision_id}"
        try:
            staging.mkdir(parents=True, exist_ok=False)
            fd = os.open(staging / "edit-input.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(private["raw"])
        except OSError:
            raise CompositionStorageError() from None
        request = VisualCompositionRequest.model_validate_json((base["result_file"].parent / "request.json").read_text("utf-8"))
        base_execution = json.loads((base["result_file"].parent / "execution.json").read_text("utf-8"))
        composition = private["python"].composition
        # Carry only warnings that cannot be recomputed from the composition (continuity).
        carried = tuple(w for w in result.creative_warnings if w.code not in COMPUTED_CODES)
        revised = result.model_copy(update={
            "generated_at": datetime.now(timezone.utc), "composition": composition,
            "creative_warnings": (*creative_warnings(composition, request), *carried)})
        execution = start_execution(staging, request, kind="review_revision", model=base_execution.get("model", result.model),
                                    ledger_path=result.spending_ledger_path, max_output_tokens=None)
        save_result(execution, revised)
        record = ReviewRevisionRecord(
            revision_id=revision_id, sequence=sequence, execution_id=result.execution_id, project_id=result.project_id,
            created_at=datetime.now(timezone.utc), base_kind=base["kind"],
            base_result=base["result_file"].relative_to(operation_dir.resolve()).as_posix(),
            base_result_sha256=base["result_sha256"], base_composition_sha256=report["base"]["composition_sha256"],
            base_revision_id=base["record"].revision_id if base["record"] else None,
            edit_input_sha256=report["edit_input_sha256"], summary=private["edits"].summary, scenes=private["scene_rows"],
            unchanged_scene_ids=private["unchanged"], composition_sha256=canonical_sha(composition.model_dump(mode="json")),
            outline_sha256=canonical_sha(result.outline.model_dump(mode="json")),
            typescript_validator=str(report["typescript_validation"].get("validator", "renderer")))
        _write(staging / "revision.json", record.model_dump(mode="json"))
        try:
            staging.rename(final)
        except OSError:
            raise CompositionStorageError() from None
    result_file = final / str(result.execution_id) / "result.json"
    verify_revision(result_file)  # the written revision must re-derive exactly
    return {**report, "mode": "accept", "accepted": True, "storage_writes": True, "revision_id": str(revision_id),
            "sequence": sequence, "revision_directory": str(final.resolve()), "result_file": str(result_file.resolve())}


def approve_visuals(result_file: Path, approved_by: str, notes: str = "") -> dict:
    """Records the owner's visual approval of one exact revision. Publication stays unauthorised."""
    record, _ = verify_revision(result_file)
    revision_dir = Path(result_file).resolve().parent.parent
    if visual_approval(revision_dir, record) is not None:
        raise ReviewEditError("already_approved", "this revision already has a visual approval")
    approval = VisualApproval(revision_id=record.revision_id, composition_sha256=record.composition_sha256,
                              approved_by=approved_by, approved_at=datetime.now(timezone.utc), notes=notes)
    _write(revision_dir / "visual-approval.json", approval.model_dump(mode="json"))
    return {**approval.model_dump(mode="json"), "approval_file": str((revision_dir / "visual-approval.json").resolve())}


def inspect_revisions(operation_dir: Path) -> list[dict]:
    rows = []
    for directory in _revision_dirs(Path(operation_dir)):
        result_file = next(directory.glob("*/result.json"), None)
        try:
            record, base = verify_revision(result_file) if result_file else (None, None)
            approval = visual_approval(directory, record)
            rows.append({"revision_id": str(record.revision_id), "sequence": record.sequence, "intact": True,
                         "base_kind": record.base_kind, "edited_scenes": [s.scene_id for s in record.scenes],
                         "result_file": str(result_file.resolve()), "revision_chain": [*base["chain"], str(record.revision_id)],
                         "human_visual_review": "approved" if approval else "pending",
                         "publication_status": "not_authorized"})
        except (ReviewEditError, CompositionStorageError):
            rows.append({"directory": str(directory), "intact": False})
    return rows

