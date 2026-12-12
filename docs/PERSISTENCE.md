# Persistent project workspace — Phase 2.8

The workspace saves project metadata and complete terminal workflow snapshots in
SQLite. It preserves completed research, scripts, factual reviews, stages, events,
usage, partial failures, and provenance across application restarts. It does not
resume interrupted generation, execute approval, or authorize publication.

The implementation uses built-in sqlite3 and the existing Pydantic contracts.
No dependency or lockfile change is needed. All demonstrations and tests are
offline; the owner's previously settled live smoke reservation is unaffected.

## Files and responsibilities

| File | Purpose |
| --- | --- |
| storage/contracts.py | ProjectRecord, SpendingAssociation, SavedWorkflowRun, and a readable run summary. Existing artifact types are composed, not copied into new definitions. |
| storage/repository.py | SQLite schema initialization, transactional writes, validated reads, duplicate/conflict rules, and connection ownership. |
| storage/service.py | PersistentWorkflowService wraps the existing ContentWorkflow and saves its normal or safe partial result. |
| storage/export.py | Human-readable, immutable copies of available artifacts. |
| storage/errors.py | Fixed-message errors without SQL or private payloads. |
| scripts/workspace.py | Project registration, inspection, and export CLI; no AI execution. |
| scripts/demo_persistence.py | Isolated synthetic success/failure, close/reopen, and export demonstration. |
| tests/test_persistence.py | Storage, transaction, service, spending association, export, CLI, and offline tests. |

## Database design

Default workspace: **data/workspace.sqlite3**. Spending remains in the separate
**data/spending.sqlite3**. Both paths are ignored by Git. The demo uses a fresh
**data/demos/persistence/<demo UUID>/workspace.sqlite3** each time and never opens
production files. Keep workspace and ledger files separate.

| Table | Columns and integrity rules |
| --- | --- |
| projects | project_id primary key, nonblank topic, optional content_category, created_at, updated_at. Categories reuse ResearchRequest's existing ContentCategory type. |
| workflow_runs | workflow_id primary key, project_id foreign key, terminal status, start/completion timestamps, result_json, optional unique budget_workflow_id and spending_ledger_path. Both spending columns must be present together. |

Foreign keys are enabled on every repository connection; referenced projects
cannot be deleted. SQL also checks terminal statuses, category values, nonblank
topics, and JSON syntax. An index supports runs by project and descending start
time, with workflow UUID as a deterministic tie-breaker. All SQL values use bound
parameters. Project/run insertion and the project's updated timestamp are committed
in one transaction; failed writes roll back. No transaction spans agent execution.

SQL constraints protect storage structure. Pydantic protects domain structure:
reads deserialize through WorkflowResult and its nested contracts, then reuse
VideoProject aggregate checks for external artifact references, including a script
saved before fact checking failed. Metadata columns must agree with the validated
JSON and registered project's topic. Invalid stored records fail explicitly rather
than being silently skipped or returned as unchecked dictionaries.

We store the complete WorkflowResult JSON, with its existing single latest_artifact
composition, instead of separate tables for every source, claim, segment, and
finding. This keeps initial writes atomic and preserves exact revision relationships
without inventing another set of artifact models. The tradeoff is larger snapshots
and Python deserialization for artifact queries. Runs are independent historical
snapshots: there is no global artifact catalog or cross-run revision uniqueness
constraint yet. A future dashboard can consume repository methods and summaries;
normalized tables should be introduced only for demonstrated query requirements.

## Schema versions and connection management

SQLite **PRAGMA user_version=1** identifies this database layout. An empty database
is initialized transactionally. Unknown versions, nonempty unversioned databases,
and unrelated tables are rejected without migration or reset. In particular,
opening the spending ledger as a workspace does not add workspace tables to it.
Future versions need explicit transactional migrations and backup/compatibility
tests. No ORM or migration framework is introduced.

The database layout version is distinct from existing Pydantic schema_version
fields in JSON. Changing either may require a migration; historical JSON must not
be silently coerced into new editorial meanings.

WorkspaceRepository owns one synchronous SQLite connection. Use a with block or
close() explicitly. The connection is closed on context exit and initialization
failure. This milestone targets serial, single-thread use; it is not a connection
pool. Inspection opens an existing database without silently creating a typo path.

## Repository interface and duplicate rules

```python
from pathlib import Path
from uuid import uuid4
from studioflow_ai.storage import WorkspaceRepository

project_id = uuid4()
with WorkspaceRepository(Path("data/workspace.sqlite3")) as repository:
    project = repository.register_project(
        project_id, "How does a 3D printer know where to move?",
        content_category="engineering",
    )
    projects = repository.list_projects()
    details = repository.get_project(project_id)
    runs = repository.list_runs(project_id)
    latest = repository.latest_run(project_id)  # None until a run is saved.
    # saved = repository.save_run(result, spending=association_or_none)
    # loaded = repository.load_run(result.workflow_id)
    # loaded.result.research / .scriptwriting / .factchecking expose what exists.
```

Registering the same project ID/topic/category is idempotent. A different topic or
category under the same ID is a conflict; project editing is not implemented.
Project update time advances on a new saved run, not on duplicate saves. Listing
runs orders by execution start, not save time. Latest selects only one snapshot.

Saving the same workflow ID, equivalent validated content, and same spending
association is idempotent. Different content or association under that ID raises
StorageConflictError; nothing is replaced. One budget UUID cannot be attached to
two workflow runs in the same workspace. Missing records raise StorageNotFoundError;
invalid input raises StorageInputError; corrupted/inconsistent snapshots raise
StorageDataError. No public method returns raw SQLite/Pydantic exception details.

## Persistent execution and spending association

```python
from scripts.demo_workflow import make_demo_configuration
from studioflow_ai.storage import PersistentWorkflowService, WorkspaceRepository

providers, request = make_demo_configuration("awaiting_human_review")
with WorkspaceRepository("data/example-workspace.sqlite3") as repository:
    repository.register_project(request.project_id, request.topic,
                                content_category=request.content_category)
    service = PersistentWorkflowService(repository, lambda budget_id: providers)
    saved = service.run(request)  # Actual three-agent ContentWorkflow; mocks only.
    assert saved.result.input_is_synthetic
```

The service validates the request and registered project before creating providers.
The request's topic/category must match registration. A provider factory receives
one new budget UUID and returns exactly three providers, in research/script/review
order. Different provider instances/models remain possible. ContentWorkflow and
agent interfaces are unchanged; their actual outputs flow downstream normally.

For later owner-authorized live execution, pass the existing SpendingLedger as
service.ledger, and have the factory construct each budgeted provider using that
**same ledger object** and the supplied **budget_workflow_id**. Public budget-bound
provider fields are checked before any generation. A missing/mismatched ledger or
budget ID is a configuration error. Non-budgeted mock providers need no ledger;
custom adapters must faithfully expose/honor their budget binding. This factory
is trusted application code, not model-selected behavior or a plugin framework.

After execution, SavedWorkflowRun.spending explicitly maps ContentWorkflow's own
workflow UUID to the factory budget UUID and the absolute ledger path. The IDs
remain distinct to preserve ContentWorkflow's existing interface. The association
is saved atomically with the result. No cost totals or copied billing entries are
stored in the workspace; the existing ledger is the only local accounting authority.
Its $5 monthly, $0.50 workflow, three-attempt defaults and zero retries are unchanged.
Existing smoke history is not rewritten, deleted, or reassigned.

Mocks normally have spending=None. If a caller explicitly prepares a ledger scope
for a mock run, an association can exist with zero ledger records; it is a reference,
not proof of charges. A fresh intended service execution gets a fresh budget ID.
Calling run again starts a new workflow; it does not resume an earlier one.

## Failures and limits of recovery

Successful/editorial terminal results and expected operational failures are saved
automatically. A failed stage preserves the completed prefix and skipped downstream
stages exactly as ContentWorkflow returned them. WorkflowExecutionError's safe
partial result is saved, then the **original exception is raised again**; its private
debug_exception is never stored. These execution bugs do not become normal review
outcomes.

If saving fails after a normal workflow return, WorkflowSaveError.run retains the
unsaved SavedWorkflowRun, including its spending association. Repair storage and
retry **repository.save_run(error.run.result, spending=error.run.spending)** without
calling the agents again. If a WorkflowExecutionError and save failure both occur,
the original workflow error is raised with a safe **persistence_error** attachment;
that WorkflowSaveError holds the same unsaved run. No automatic retry, regeneration,
refund, or spending reset occurs. Storage failure before execution prevents calls.

Terminal snapshots and spending use separate transactions/databases. A crash before
the terminal save can leave durable spending with no saved workflow association or
artifacts. This is explicitly not checkpoint recovery or a distributed transaction.
Original WorkflowRequest data is not stored separately; evidence is available in
completed artifacts, not in an unsuccessful research attempt. Full interrupted
execution recovery, request archival, backups, retention, cancellation, scheduling,
and reconciliation remain future work.

## CLI

All commands run from the repository root and perform no generation. Registering
metadata for the future real pilot does not create research or spend money:

```sh
.venv/bin/python -m scripts.workspace create-project --project-id a1000000-0000-4000-8000-000000000001 --topic "How does a 3D printer know where to move?" --category engineering
.venv/bin/python -m scripts.workspace projects
.venv/bin/python -m scripts.workspace project a1000000-0000-4000-8000-000000000001
.venv/bin/python -m scripts.workspace runs a1000000-0000-4000-8000-000000000001
.venv/bin/python -m scripts.workspace latest a1000000-0000-4000-8000-000000000001
```

For a saved workflow, substitute its UUID:

```sh
.venv/bin/python -m scripts.workspace run WORKFLOW_UUID
.venv/bin/python -m scripts.workspace run WORKFLOW_UUID --full
.venv/bin/python -m scripts.workspace export WORKFLOW_UUID
```

Use **--database PATH** before the subcommand to inspect a demo or other workspace.
The demo prints its database path and exact saved workflow IDs. Missing databases
fail with a safe error instead of creating empty workspaces during inspection.
create-project is the workspace command that permits initialization. Output is formatted
JSON with exit 0 on success, 1 on storage errors, or argparse's usage exit for
invalid command syntax. scripts.workspace has no generation command. Phase 2.9's
separate [run_content](CONTENT_PRODUCTION.md) command optionally executes through
the same PersistentWorkflowService, then uses these existing inspection/export
operations. It defaults to dry-run and makes no storage writes in that mode.

## Export copies

export_run(repository, workflow_id) writes alongside the database:
**exports/<project UUID>/<workflow UUID>/**. With the default database this is
under ignored data/exports; the demo keeps copies inside its isolated data directory.
Identifiers are validated UUIDs, never free-form topic/path strings.

| File | Content |
| --- | --- |
| workflow.json | Complete existing WorkflowResult, including stages/events/usage/failure. |
| research.json | Available ResearchResult with authoritative source records and provenance. |
| script.json | Available ScriptwritingResult with research handoff, revision, timing, and review labels. |
| fact_check.json | Available FactCheckingResult, coverage, every finding, exact revision, and limitations. |
| summary.json | IDs, status, available artifacts, spending reference, usage, provenance, review labels, warnings, and approval/authorization status. |

Only available artifacts are exported. No empty script/review is invented for a
failed run. A temporary sibling directory is renamed after all files are written;
write failure removes that staging directory and leaves the database untouched.
Identical repeat exports succeed; edited/incomplete copies cause a conflict rather
than being overwritten. Symlink redirection is rejected. Serial local execution
is assumed; concurrent export coordination and power-loss guarantees need future
work. The database remains authoritative; editing JSON does not update it.

Artifacts intentionally contain private source text/narration and local ledger
paths. They are inspectable workspace data, not redacted logs or public release
assets. Do not commit or publish them automatically. Synthetic/simulated notices,
unreviewed original worker labels, not_approved, and not_authorized survive export.
Even a complete nonblocking review is not factual certainty or publication readiness.

## Offline demonstration

```sh
.venv/bin/python -m scripts.demo_persistence
```

This executes the existing three-agent ContentWorkflow through the persistent
service, saves a complete nonblocking review and a scriptwriting timeout, closes
the connection, reopens the file, validates identical reconstructed results, and
exports all available artifacts. Complete output has five files; the failed run
has research.json, workflow.json, and summary.json. The outer notice and artifacts
label all content SIMULATED/SYNTHETIC and unsuitable for publication. No production
workspace, API credentials, or existing spending history is opened.
