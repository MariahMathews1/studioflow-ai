"""SQLite workspace repository: terminal snapshots, not execution checkpoints."""

from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
import sqlite3
from uuid import UUID

from pydantic import ValidationError

from studioflow_ai.agents.research import ContentCategory
from studioflow_ai.models import VideoProject
from studioflow_ai.workflows import WorkflowResult

from .contracts import ProjectRecord, SavedWorkflowRun, SpendingAssociation
from .errors import (
    StorageConflictError, StorageDataError, StorageError, StorageInputError,
    StorageNotFoundError, StorageVersionError,
)


SCHEMA_VERSION = 1
DEFAULT_DATABASE = Path("data/workspace.sqlite3")
SCHEMA = (
    """CREATE TABLE projects (
        project_id TEXT PRIMARY KEY NOT NULL,
        topic TEXT NOT NULL CHECK(length(trim(topic)) > 0),
        content_category TEXT CHECK(content_category IN
            ('technology','science','computing','robotics','engineering')),
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    )""",
    """CREATE TABLE workflow_runs (
        workflow_id TEXT PRIMARY KEY NOT NULL,
        project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE RESTRICT,
        status TEXT NOT NULL CHECK(status IN
            ('awaiting_human_review','revision_required','review_incomplete','failed')),
        started_at TEXT NOT NULL, completed_at TEXT NOT NULL,
        result_json TEXT NOT NULL CHECK(json_valid(result_json)),
        budget_workflow_id TEXT UNIQUE, spending_ledger_path TEXT,
        CHECK ((budget_workflow_id IS NULL AND spending_ledger_path IS NULL)
            OR (budget_workflow_id IS NOT NULL AND spending_ledger_path IS NOT NULL))
    )""",
    "CREATE INDEX workflow_project_started ON workflow_runs(project_id, started_at DESC, workflow_id DESC)",
)


def _identifier(value: UUID) -> str:
    if not isinstance(value, UUID):
        raise StorageInputError()
    return str(value)


def _safe_sql_errors(operation):
    """Translate after transaction/context-manager unwinding clears raw errors."""
    @wraps(operation)
    def call(*args, **kwargs):
        try:
            return operation(*args, **kwargs)
        except sqlite3.Error:
            pass
        raise StorageError()
    return call


def _utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _validate_artifacts(result: WorkflowResult) -> None:
    # WorkflowResult validates lifecycle/metadata. Reuse the existing aggregate
    # for external artifact references even when failure left a script unreviewed.
    VideoProject(
        id=result.project_id, topic=result.topic,
        research_briefs=(result.research.brief,) if result.research else (),
        scripts=(result.scriptwriting.script,) if result.scriptwriting else (),
        fact_check_reports=(result.factchecking.report.research_report,) if result.factchecking else (),
    )


class WorkspaceRepository:
    """Own one SQLite connection; use as a context manager or call close()."""

    def __init__(
        self, path: Path = DEFAULT_DATABASE, *, create: bool = True,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._db = None
        error = None
        try:
            self.path = Path(path).resolve()
            if not create and not self.path.is_file():
                raise StorageNotFoundError()
            if create:
                self.path.parent.mkdir(parents=True, exist_ok=True)
            # mode=rw avoids silently creating a typo path during CLI inspection.
            self._db = sqlite3.connect(
                self.path.as_uri() + ("?mode=rwc" if create else "?mode=rw"),
                uri=True, timeout=5,
            )
            self._db.row_factory = sqlite3.Row
            self._db.execute("PRAGMA foreign_keys=ON")
            with self._operation(write=True) as db:
                version = db.execute("PRAGMA user_version").fetchone()[0]
                tables = {row[0] for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )}
                if version == 0 and not tables and create:
                    for statement in SCHEMA:
                        db.execute(statement)
                    db.execute("PRAGMA user_version=1")
                elif version != SCHEMA_VERSION or tables != {"projects", "workflow_runs"}:
                    # In particular, do not initialize over the spending database.
                    raise StorageVersionError()
        except (sqlite3.Error, OSError, ValueError, TypeError):
            error = StorageError()
        except StorageError as exc:
            error = exc
        if error is not None:
            self.close()
            raise error

    def __enter__(self):
        if self._db is None:
            raise StorageError()
        return self

    def __exit__(self, *_):
        self.close()

    @_safe_sql_errors
    def close(self) -> None:
        if self._db is not None:
            self._db.close()
            self._db = None

    @contextmanager
    def _operation(self, *, write=False):
        if self._db is None:
            raise StorageError()
        with self._db:
            if write:
                self._db.execute("BEGIN IMMEDIATE")
            yield self._db

    @staticmethod
    def _project(row) -> ProjectRecord:
        record = None
        if row is not None:
            try:
                record = ProjectRecord.model_validate(dict(row))
            except (ValidationError, TypeError, ValueError):
                pass
        if record is None:
            raise StorageDataError()
        return record

    @staticmethod
    def _run(db, row) -> SavedWorkflowRun:
        run = None
        try:
            result = WorkflowResult.model_validate_json(row["result_json"])
            _validate_artifacts(result)
            association = None
            if row["budget_workflow_id"] is not None or row["spending_ledger_path"] is not None:
                association = SpendingAssociation(
                    budget_workflow_id=row["budget_workflow_id"], ledger_path=row["spending_ledger_path"],
                )
            parent = db.execute("SELECT * FROM projects WHERE project_id=?", (row["project_id"],)).fetchone()
            project = WorkspaceRepository._project(parent)
            if (str(result.workflow_id), str(result.project_id), result.status.value,
                _utc(result.started_at), _utc(result.completed_at), result.topic) == (
                row["workflow_id"], row["project_id"], row["status"], row["started_at"],
                row["completed_at"], project.topic,
            ):
                run = SavedWorkflowRun(result=result, spending=association)
        except (ValidationError, TypeError, ValueError):
            pass
        if run is None:
            raise StorageDataError()
        return run

    @_safe_sql_errors
    def register_project(
        self, project_id: UUID, topic: str, *, content_category: ContentCategory | None = None,
    ) -> ProjectRecord:
        key = _identifier(project_id)
        candidate = None
        try:
            instant = self._now()
            candidate = ProjectRecord(project_id=project_id, topic=topic,
                                      content_category=content_category, created_at=instant, updated_at=instant)
        except (ValidationError, TypeError, ValueError):
            pass
        if candidate is None:
            raise StorageInputError()
        with self._operation(write=True) as db:
            row = db.execute("SELECT * FROM projects WHERE project_id=?", (key,)).fetchone()
            if row is not None:
                existing = self._project(row)
                if (existing.topic, existing.content_category) != (candidate.topic, candidate.content_category):
                    raise StorageConflictError()
                return existing
            db.execute("INSERT INTO projects VALUES (?,?,?,?,?)", (
                key, candidate.topic, candidate.content_category,
                _utc(candidate.created_at), _utc(candidate.updated_at),
            ))
        return candidate

    @_safe_sql_errors
    def get_project(self, project_id: UUID) -> ProjectRecord:
        with self._operation() as db:
            row = db.execute("SELECT * FROM projects WHERE project_id=?", (_identifier(project_id),)).fetchone()
            if row is None:
                raise StorageNotFoundError()
            return self._project(row)

    @_safe_sql_errors
    def list_projects(self) -> tuple[ProjectRecord, ...]:
        with self._operation() as db:
            return tuple(self._project(row) for row in db.execute(
                "SELECT * FROM projects ORDER BY created_at,project_id"
            ))

    @_safe_sql_errors
    def save_run(
        self, result: WorkflowResult, *, spending: SpendingAssociation | None = None,
    ) -> SavedWorkflowRun:
        candidate = None
        if isinstance(result, WorkflowResult):
            try:
                # JSON validation rechecks nested snapshots and all existing validators.
                candidate = SavedWorkflowRun.model_validate_json(SavedWorkflowRun(
                    result=result, spending=spending,
                ).model_dump_json(warnings=False))
                _validate_artifacts(candidate.result)
            except (ValidationError, TypeError, ValueError):
                candidate = None
        if candidate is None:
            raise StorageInputError()
        result = candidate.result
        with self._operation(write=True) as db:
            parent = db.execute("SELECT * FROM projects WHERE project_id=?", (str(result.project_id),)).fetchone()
            if parent is None:
                raise StorageNotFoundError()
            project = self._project(parent)
            if project.topic != result.topic:
                raise StorageConflictError()
            row = db.execute("SELECT * FROM workflow_runs WHERE workflow_id=?", (str(result.workflow_id),)).fetchone()
            if row is not None:
                existing = self._run(db, row)
                if existing != candidate:
                    raise StorageConflictError()
                return existing
            association = candidate.spending
            if association is not None and db.execute(
                "SELECT 1 FROM workflow_runs WHERE budget_workflow_id=?",
                (str(association.budget_workflow_id),),
            ).fetchone():
                raise StorageConflictError()
            db.execute("INSERT INTO workflow_runs VALUES (?,?,?,?,?,?,?,?)", (
                str(result.workflow_id), str(result.project_id), result.status.value,
                _utc(result.started_at), _utc(result.completed_at), result.model_dump_json(),
                str(association.budget_workflow_id) if association else None,
                association.ledger_path if association else None,
            ))
            updated = max(project.updated_at, self._now())
            db.execute("UPDATE projects SET updated_at=? WHERE project_id=?",
                       (_utc(updated), str(result.project_id)))
        return candidate

    @_safe_sql_errors
    def load_run(self, workflow_id: UUID) -> SavedWorkflowRun:
        with self._operation() as db:
            row = db.execute("SELECT * FROM workflow_runs WHERE workflow_id=?", (_identifier(workflow_id),)).fetchone()
            if row is None:
                raise StorageNotFoundError()
            return self._run(db, row)

    @_safe_sql_errors
    def list_runs(self, project_id: UUID) -> tuple[SavedWorkflowRun, ...]:
        key = _identifier(project_id)
        with self._operation() as db:
            parent = db.execute("SELECT * FROM projects WHERE project_id=?", (key,)).fetchone()
            if parent is None:
                raise StorageNotFoundError()
            self._project(parent)
            return tuple(self._run(db, row) for row in db.execute(
                "SELECT * FROM workflow_runs WHERE project_id=? ORDER BY started_at DESC,workflow_id DESC",
                (key,),
            ).fetchall())

    @_safe_sql_errors
    def latest_run(self, project_id: UUID) -> SavedWorkflowRun | None:
        key = _identifier(project_id)
        with self._operation() as db:
            parent = db.execute("SELECT * FROM projects WHERE project_id=?", (key,)).fetchone()
            if parent is None:
                raise StorageNotFoundError()
            self._project(parent)
            row = db.execute(
                "SELECT * FROM workflow_runs WHERE project_id=? ORDER BY started_at DESC,workflow_id DESC LIMIT 1",
                (key,),
            ).fetchone()
            return self._run(db, row) if row is not None else None
