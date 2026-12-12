"""Exclusive local scene attempts and versioned assemblies, not crash recovery."""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, ValidationError, model_validator

from studioflow_ai.models import ContractModel
from studioflow_ai.providers import ProviderError, TokenUsage
from studioflow_ai.storyboard.contracts import ComponentType
from .agent import VisualCompositionInputError, VisualCompositionRequest, combined_simulation
from .scene_agent import SceneContent, SceneOperation, SceneRequest, SceneResult, validate_scene_result
from .text_fit import LayoutAdjustment, TextFitDiagnostic
from .service import CompositionStorageError, _write, root_directory, load_result


class SceneAttempt(ContractModel):
    execution_id: UUID
    attempt_id: UUID
    scene_id: str
    sequence: int
    regeneration: bool
    started_at: AwareDatetime
    previous_attempt_ids: tuple[UUID, ...] = ()
    text_fit_recovery: bool = False


class SceneFailure(ContractModel):
    error: str
    validation_rule_codes: tuple[str, ...] = ()
    provider: str | None = None
    model: str | None = None
    request_id: str | None = None
    usage: TokenUsage | None = None
    provider_is_simulated: bool | None = None
    diagnostics: tuple[TextFitDiagnostic, ...] = ()
    layout_adjustments: tuple[LayoutAdjustment, ...] = ()


class TextRecoveryGrant(ContractModel):
    execution_id: UUID
    scene_id: str
    failed_attempt_ids: tuple[UUID, UUID]
    authorized_at: AwareDatetime
    policy: str = "text-fit-v1"


Sha256Hex = Field(pattern=r"^[0-9a-f]{64}$")


class RepairRequirement(ContractModel):
    """A violation offline repair does not fix: it needs a human-edited candidate."""
    rule_code: str
    path: str
    message: str
    beat_id: str | None = None
    component: ComponentType | None = None
    duration_frames: int | None = None
    storyboard_on_screen_text: tuple[str, ...] = ()
    storyboard_visual_description: str | None = None
    storyboard_motion: str | None = None
    claim_ids: tuple[UUID, ...] = ()
    element_count: int
    element_limit: int = 12
    reason: str


class ContentChange(ContractModel):
    change: Literal["added", "removed", "modified"]
    element_id: str
    fields: tuple[str, ...] = ()


class SceneRepairRecord(ContractModel):
    """Provenance and change history of one versioned offline repair. No provider call."""
    repair_schema: Literal["studioflow.scene-repair.v1"] = "studioflow.scene-repair.v1"
    repair_id: UUID
    sequence: int = Field(ge=1)
    execution_id: UUID
    scene_id: str
    created_at: AwareDatetime
    policy: Literal["offline-repair-v1"] = "offline-repair-v1"
    source_attempt_id: UUID
    source_candidate_sha256: str = Sha256Hex
    source_failure_codes: tuple[str, ...]
    origin: Literal["source_candidate", "human_edit"]
    human_edit_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    candidate_sha256: str = Sha256Hex
    before_codes: tuple[str, ...]
    after_codes: tuple[str, ...]
    layout_adjustments: tuple[LayoutAdjustment, ...] = ()
    content_changes: tuple[ContentChange, ...] = ()
    requirements: tuple[RepairRequirement, ...] = ()
    review_warnings: tuple[str, ...] = ()
    status: Literal["validated", "requires_human_edit"]
    accepted: bool
    provider_calls: Literal[0] = 0
    human_review_status: Literal["pending"] = "pending"
    publication_status: Literal["not_authorized"] = "not_authorized"

    @model_validator(mode="after")
    def validate_record(self) -> Self:
        if ((self.status == "validated") != (not self.after_codes and not self.requirements)
                or self.accepted and self.status != "validated"
                or (self.origin == "human_edit") != (self.human_edit_sha256 is not None)):
            raise ValueError("inconsistent repair record")
        return self


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_model(path: Path, model):
    parsed = None
    try:
        parsed = model.model_validate_json(path.read_text("utf-8"))
    except (OSError, UnicodeError, ValidationError, ValueError):
        pass
    if parsed is None:
        raise CompositionStorageError()
    return parsed


class SceneStore:
    def __init__(self, directory: Path):
        self.directory = Path(directory)
        request = read_model(self.directory / "request.json", VisualCompositionRequest)
        metadata = None
        try:
            metadata = json.loads((self.directory / "operation.json").read_text("utf-8"))
            self.operation = SceneOperation.model_validate({**metadata, "request": request})
            execution = json.loads((self.directory / "execution.json").read_text("utf-8"))
            if (self.directory.name != str(request.execution_id)
                    or execution != self.execution_metadata(self.operation)):
                metadata = None
        except (OSError, UnicodeError, ValidationError, ValueError, TypeError):
            metadata = None
        if metadata is None:
            raise CompositionStorageError()

    @classmethod
    def create(cls, data_dir: Path, operation: SceneOperation):
        valid = read_valid_operation(operation)
        directory = root_directory(data_dir, valid.request, demo=valid.mode == "mock") / "scene-operations" / str(valid.execution_id)
        _write(directory / "request.json", valid.request.model_dump(mode="json"))
        _write(directory / "execution.json", cls.execution_metadata(valid))
        _write(directory / "operation.json", valid.model_dump(mode="json", exclude={"request"}))
        return cls(directory)

    @staticmethod
    def execution_metadata(operation: SceneOperation) -> dict:
        board = operation.request.storyboard.storyboard
        return {"execution_id": str(operation.execution_id), "project_id": str(board.project_id),
                "storyboard_id": str(board.id), "script_id": str(board.script_id), "script_revision": board.script_revision,
                "narration_fingerprint": board.narration_fingerprint, "initial_maximum_calls": len(board.scenes),
                "maximum_attempts_per_scene": 2, "automatic_retries": 0,
                "monthly_allowance_usd": "5.00", "operation_allowance_usd": "0.50",
                "budget_workflow_id": str(operation.execution_id) if operation.spending_ledger_path else None,
                "human_review_status": "pending", "publication_status": "not_authorized"}

    @contextmanager
    def lock(self):
        path = self.directory / ".lock"
        handle = None
        try:
            handle = path.open("x", encoding="utf-8")
        except OSError:
            pass
        if handle is None:
            raise CompositionStorageError()
        try:
            yield
        finally:
            handle.close()
            try:
                path.unlink()
            except OSError:
                raise CompositionStorageError() from None

    @property
    def scene_ids(self):
        return [scene.scene_id for scene in self.operation.request.storyboard.storyboard.scenes]

    def _repair_results(self) -> dict[UUID, SceneResult]:
        """Accepted offline repair results, validated without consulting attempts."""
        results = {}
        for path in sorted((self.directory / "repairs").glob("[0-9]*/result.json")):
            result = read_model(path, SceneResult)
            try:
                validate_scene_result(self.operation, result)
            except (ProviderError, VisualCompositionInputError):
                raise CompositionStorageError() from None
            if result.repaired_from_attempt_id is None or path.parent.name[5:] != str(result.attempt_id):
                raise CompositionStorageError()
            results[result.attempt_id] = result
        return results

    def attempts(self) -> list[tuple[Path, SceneAttempt, SceneResult | None, SceneFailure | None]]:
        attempts = []
        repaired = self._repair_results()
        for path in sorted((self.directory / "attempts").glob("*")):
            start = read_model(path / "started.json", SceneAttempt)
            if (start.execution_id != self.operation.execution_id or start.scene_id not in self.scene_ids
                    or start.sequence != len(attempts) + 1 or path.name != f"{start.sequence:04d}-{start.attempt_id}"):
                raise CompositionStorageError()
            result = read_model(path / "result.json", SceneResult) if (path / "result.json").exists() else None
            failure = read_model(path / "scene-failure.json", SceneFailure) if (path / "scene-failure.json").exists() else None
            if result is not None:
                try:
                    validate_scene_result(self.operation, result)
                except (ProviderError, VisualCompositionInputError):
                    raise CompositionStorageError() from None
                if result.attempt_id != start.attempt_id or result.scene.scene_id != start.scene_id or failure is not None:
                    raise CompositionStorageError()
            prior = [row for row in attempts if row[1].scene_id == start.scene_id]
            recovery_ok = False
            if len(prior) == 2 and start.text_fit_recovery:
                grant = read_model(self.directory / "text-fit-recovery-grant.json", TextRecoveryGrant)
                recovery_ok = (grant.policy == "text-fit-v1" and grant.execution_id == self.operation.execution_id
                               and grant.scene_id == start.scene_id and grant.failed_attempt_ids == tuple(row[1].attempt_id for row in prior)
                               and all(row[2] is None and row[3] is not None and row[3].error == "InvalidResponseError"
                                       and set(row[3].validation_rule_codes) == {"text_does_not_fit"} for row in prior))
            if (bool(prior) != start.regeneration or len(prior) >= 2 and not recovery_ok
                    or start.text_fit_recovery and not recovery_ok
                    or start.text_fit_recovery and any(row[1].text_fit_recovery for row in attempts)):
                raise CompositionStorageError()
            previous = {**repaired, **{row[1].attempt_id: row[2] for row in attempts if row[2] is not None}}
            if any(aid not in previous or self.scene_ids.index(previous[aid].scene.scene_id) >= self.scene_ids.index(start.scene_id)
                   for aid in start.previous_attempt_ids):
                raise CompositionStorageError()
            attempts.append((path, start, result, failure))
        return attempts

    def repairs(self, attempts=None) -> list[tuple[Path, SceneRepairRecord, SceneResult | None]]:
        """Versioned offline repairs. Each names its failed source attempt and keeps
        that attempt's files byte-identical (checked by digest)."""
        attempts = self.attempts() if attempts is None else attempts
        by_id = {start.attempt_id: (path, start, result, failure) for path, start, result, failure in attempts}
        rows, accepted = [], set()
        for path in sorted((self.directory / "repairs").glob("[0-9]*")):
            record = read_model(path / "repair.json", SceneRepairRecord)
            source = by_id.get(record.source_attempt_id)
            result = read_model(path / "result.json", SceneResult) if (path / "result.json").exists() else None
            try:
                intact = (source is not None and file_sha256(source[0] / "candidate.json") == record.source_candidate_sha256
                          and file_sha256(path / "candidate.json") == record.candidate_sha256)
            except OSError:
                intact = False
            if (not intact or record.execution_id != self.operation.execution_id or record.sequence != len(rows) + 1
                    or path.name != f"{record.sequence:04d}-{record.repair_id}"
                    or source[1].scene_id != record.scene_id or source[2] is not None or source[3] is None
                    or record.accepted != (result is not None)):
                raise CompositionStorageError()
            if result is not None:
                try:
                    validate_scene_result(self.operation, result)
                except (ProviderError, VisualCompositionInputError):
                    raise CompositionStorageError() from None
                if (result.attempt_id != record.repair_id or result.repaired_from_attempt_id != record.source_attempt_id
                        or result.scene.scene_id != record.scene_id or record.source_attempt_id in accepted):
                    raise CompositionStorageError()
                accepted.add(record.source_attempt_id)
            rows.append((path, record, result))
        return rows

    def _accepted(self, attempts) -> dict[UUID, SceneResult]:
        return {record.source_attempt_id: result for _, record, result in self.repairs(attempts) if result is not None}

    def latest(self) -> dict[str, SceneResult | None]:
        """Outcome of each attempted scene's LATEST attempt: its result, an accepted
        offline repair of that failed attempt, or None (failed/interrupted)."""
        attempts = self.attempts()
        accepted = self._accepted(attempts)
        return {start.scene_id: result if result is not None else accepted.get(start.attempt_id)
                for _, start, result, _ in attempts}

    def selected(self) -> tuple[SceneResult, ...]:
        attempts = self.attempts()
        accepted = self._accepted(attempts)
        latest = {}
        for _, start, result, _ in attempts:
            chosen = result if result is not None else accepted.get(start.attempt_id)
            if chosen is not None:
                latest[start.scene_id] = chosen
        return tuple(latest[sid] for sid in self.scene_ids if sid in latest)

    def recovery_plan(self, scene_id: str) -> dict:
        prior = [row for row in self.attempts() if row[1].scene_id == scene_id]
        grant_file = self.directory / "text-fit-recovery-grant.json"
        grant = read_model(grant_file, TextRecoveryGrant) if grant_file.exists() else None
        eligible = (len(prior) == 2 and all(row[2] is None and row[3] is not None
                    and row[3].error == "InvalidResponseError" and set(row[3].validation_rule_codes) == {"text_does_not_fit"} for row in prior))
        eligible = eligible and (grant is None or grant.policy == "text-fit-v1" and grant.execution_id == self.operation.execution_id
                                and grant.scene_id == scene_id and grant.failed_attempt_ids == tuple(row[1].attempt_id for row in prior))
        ceiling = len(self.scene_ids) + sum(start.regeneration for _, start, _, _ in self.attempts())
        return {"scene_id": scene_id, "eligible": bool(eligible), "additional_generation_calls": 1 if eligible else 0,
                "current_call_limit": ceiling, "recovery_call_limit": ceiling + int(bool(eligible)),
                "candidate_available": bool(prior and (prior[-1][0] / "candidate.json").is_file()),
                "previous_rule_codes": sorted({code for _, _, _, failure in prior if failure for code in failure.validation_rule_codes}),
                "previous_diagnostics": [d.model_dump(mode="json") for _, _, _, failure in prior if failure for d in failure.diagnostics],
                "budget_workflow_id": str(self.operation.execution_id), "operation_allowance_usd": "0.50", "monthly_allowance_usd": "5.00"}

    def start(self, scene_id: str, *, regenerate: bool, recover_text_fit: bool = False) -> tuple[Path, SceneRequest]:
        attempts = self.attempts()
        prior = [row for row in attempts if row[1].scene_id == scene_id]
        if (scene_id not in self.scene_ids or bool(prior) != regenerate
                or (not recover_text_fit and len(prior) >= 2)
                or (recover_text_fit and not self.recovery_plan(scene_id)["eligible"])):
            raise VisualCompositionInputError()
        if recover_text_fit and not (self.directory / "text-fit-recovery-grant.json").exists():
            grant = TextRecoveryGrant(execution_id=self.operation.execution_id, scene_id=scene_id,
                                     failed_attempt_ids=tuple(row[1].attempt_id for row in prior),
                                     authorized_at=datetime.now(timezone.utc))
            _write(self.directory / "text-fit-recovery-grant.json", grant.model_dump(mode="json"))
        # One explicit regeneration grant per scene, never automatic retries.
        previous = tuple(result for result in self.selected()
                         if self.scene_ids.index(result.scene.scene_id) < self.scene_ids.index(scene_id))
        failures = [failure for _, _, _, failure in prior if failure]
        request = SceneRequest(operation=self.operation, scene_id=scene_id, previous_scenes=previous,
                               previous_validation_codes=tuple(sorted({code for f in failures for code in f.validation_rule_codes})),
                               previous_diagnostics=tuple(d for f in failures[-2:] for d in f.diagnostics)[-12:])
        start = SceneAttempt(execution_id=self.operation.execution_id, attempt_id=request.attempt_id,
                             scene_id=scene_id, sequence=len(attempts) + 1, regeneration=regenerate,
                             started_at=datetime.now(timezone.utc), previous_attempt_ids=tuple(r.attempt_id for r in previous),
                             text_fit_recovery=recover_text_fit)
        path = self.directory / "attempts" / f"{start.sequence:04d}-{start.attempt_id}"
        _write(path / "started.json", start.model_dump(mode="json"))
        return path, request

    def save_scene(self, path: Path, result: SceneResult):
        result = SceneResult.model_validate_json(result.model_dump_json())
        validate_scene_result(self.operation, result)
        start = read_model(path / "started.json", SceneAttempt)
        if start.attempt_id != result.attempt_id or start.scene_id != result.scene.scene_id:
            raise CompositionStorageError()
        _write(path / "result.json", result.model_dump(mode="json"))

    def save_error(self, path: Path, error: ProviderError, response=None):
        failure = SceneFailure(error=type(error).__name__, validation_rule_codes=tuple(sorted({i.error_type for i in getattr(error, "issues", ())})),
                               provider=response.provider if response else None, model=response.model if response else None,
                               request_id=response.request_id if response else None, usage=response.usage if response else None,
                               provider_is_simulated=response.is_simulated if response else None,
                               diagnostics=getattr(error, "text_fit_diagnostics", ()),
                               layout_adjustments=getattr(error, "layout_adjustments", ()))
        _write(path / "scene-failure.json", failure.model_dump(mode="json"))

    def save_candidate(self, path: Path, candidate: SceneContent, response):
        """Only schema-valid output configuration; never raw prompts or responses.

        Private, exclusive mode 0600. Old failures without this artifact cannot be
        reconstructed from usage metadata. Diagnostics never include its text.
        """
        failed = False
        try:
            payload = {"execution_id": str(self.operation.execution_id), "attempt_id": str(read_model(path / "started.json", SceneAttempt).attempt_id),
                       "content": candidate.model_dump(mode="json"),
                       "response_metadata": response.model_dump(mode="json", exclude={"content"})}
            fd = os.open(path / "candidate.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        except OSError:
            failed = True
        if failed:
            raise CompositionStorageError()

    def inspect(self) -> dict:
        attempts = self.attempts()
        repairs = self.repairs(attempts)
        accepted = {record.source_attempt_id: result for _, record, result in repairs if result is not None}
        selected = {result.scene.scene_id: result for result in self.selected()}
        rows = []
        for sid in self.scene_ids:
            history = [row for row in attempts if row[1].scene_id == sid]
            latest = history[-1] if history else None
            done = latest is not None and (latest[2] is not None or latest[1].attempt_id in accepted)
            rows.append({"scene_id": sid, "status": ("pending" if latest is None else "completed" if done else "failed" if latest[3] else "interrupted"),
                         "selected_attempt_id": str(selected[sid].attempt_id) if sid in selected else None,
                         "offline_repairs": [{"repair_id": str(record.repair_id), "source_attempt_id": str(record.source_attempt_id),
                                              "origin": record.origin, "status": record.status, "accepted": record.accepted,
                                              "record": str(path / "repair.json")}
                                             for path, record, _ in repairs if record.scene_id == sid],
                         "attempts": [{"attempt_id": str(start.attempt_id), "regeneration": start.regeneration,
                                       "text_fit_recovery": start.text_fit_recovery,
                                       "result": str(path / "result.json") if result else None,
                                       "failure": failure.model_dump(mode="json") if failure else None,
                                       "provider": result.provider if result else None, "model": result.model if result else None,
                                       "usage": result.usage.model_dump(mode="json") if result and result.usage else None,
                                       "provider_is_simulated": result.provider_is_simulated if result else None,
                                       "layout_adjustments": [c.model_dump(mode="json") for c in result.layout_adjustments] if result else []}
                                      for path, start, result, failure in history]})
        assembly_files = sorted((self.directory / "assemblies").glob("*/*/result.json"))
        current_assemblies = []
        successful = {str(result.attempt_id): result for _, _, result, _ in attempts if result is not None}
        successful.update({str(result.attempt_id): result for result in accepted.values()})
        for path in assembly_files:
            result = load_result(path)
            selection = None
            try:
                selection = json.loads((path.parent / "selection.json").read_text("utf-8"))
            except (OSError, ValueError, UnicodeError):
                pass
            if not isinstance(selection, dict):
                raise CompositionStorageError()
            ids = selection.get("attempt_ids")
            if (not isinstance(ids, list) or any(not isinstance(aid, str) or aid not in successful for aid in ids)
                    or [successful[aid].scene.scene_id for aid in ids] != self.scene_ids
                    or result.execution_id != self.operation.execution_id
                    or result.composition.scenes != tuple(successful[aid].scene for aid in ids)):
                raise CompositionStorageError()
            if selection.get("attempt_ids") == [str(selected[sid].attempt_id) for sid in self.scene_ids if sid in selected]:
                current_assemblies.append(str(path.resolve()))
        return {"execution_id": str(self.operation.execution_id), "directory": str(self.directory.resolve()),
                "project_id": str(self.operation.request.context.script.project_id),
                "status": "failed" if any(r["status"] in {"failed", "interrupted"} for r in rows) else "awaiting_human_review" if current_assemblies else "ready_to_assemble" if len(selected) == len(rows) else "partial",
                "budget_workflow_id": str(self.operation.execution_id) if self.operation.spending_ledger_path else None,
                "spending_ledger_path": self.operation.spending_ledger_path,
                "maximum_attempted_calls": len(rows) + sum(start.regeneration for _, start, _, _ in attempts),
                "provider_attempts_recorded": len(attempts), "offline_repairs_accepted": len(accepted),
                "human_review_status": "pending", "publication_status": "not_authorized",
                "input_is_synthetic": self.operation.request.context.input_is_synthetic,
                "is_simulated": combined_simulation(self.operation.request, self.operation.mode == "mock" or any(r.provider_is_simulated for r in selected.values())),
                "scenes": rows,
                "assemblies": [str(p.resolve()) for p in assembly_files], "current_assemblies": current_assemblies}


def read_valid_operation(operation: SceneOperation) -> SceneOperation:
    valid = None
    try:
        valid = SceneOperation.model_validate_json(operation.model_dump_json(warnings=False))
    except (ValidationError, ValueError, AttributeError):
        pass
    if valid is None:
        raise VisualCompositionInputError()
    return valid
