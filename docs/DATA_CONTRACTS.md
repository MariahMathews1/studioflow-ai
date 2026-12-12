# Agent data contracts — Phase 2.1

Phase 5.4 composes `SceneOperation`, `SceneRequest`, `SceneResult`, `SceneAttempt`
and `SceneFailure` around existing storyboard/script/narration identities.
`SceneContent` reuses VisualElement and adds typed recurring-object bindings only;
software supplies scene ID and canonical element IDs. Complete assembly returns the
existing VisualCompositionResult and renderer props. Actual usage stays per attempt,
including post-response validation failures; no mixed usage total is fabricated.
See [SCENE_COMPOSITION_WORKFLOW.md](SCENE_COMPOSITION_WORKFLOW.md).

Phase 5.3 adds composed `VisualCompositionRequest`/`VisualCompositionResult` and a
creative-only `CompositionDraft` in `visual/agent.py`. They reuse StoryboardResult,
StoryboardRequest, ApprovalRecord, SceneComposition, VisualComposition and
StoryboardOutline. No existing cross-language contract changes. AI output cannot
set identity, timing or review status. Result snapshots include usage, spending
association, seven typed advisory warning codes, explicit pending human review and
not-authorized publication. See [VISUAL_COMPOSITION_AGENT.md](VISUAL_COMPOSITION_AGENT.md).

Phase 2.1 implements data shapes and validation in `studioflow_ai/models.py`.
These editorial models perform no network/database operations or approval workflow.
All examples in `tests/fixtures/synthetic_pilot.json` are fictional.
Phase 2.2 adds offline generation envelopes and parsing without changing these
contracts; see [AI_PROVIDERS.md](AI_PROVIDERS.md). Parsing a provider's response
does not replace `VideoProject` aggregate validation or factual verification.
Phase 2.3 adds ResearchRequest/ResearchResult and a supplied-evidence worker without
changing the nine existing models; see [RESEARCH_AGENT.md](RESEARCH_AGENT.md).
Phase 2.4 adds ScriptwritingRequest/ScriptwritingResult around unchanged VideoScript
and ScriptSegment contracts; see [SCRIPTWRITING_AGENT.md](SCRIPTWRITING_AGENT.md).
Phase 2.5 adds a composed ScriptFactCheckReport and narration review models, plus
FactCheckingRequest/Result; see [FACT_CHECKING_AGENT.md](FACT_CHECKING_AGENT.md).
Phase 2.6 adds separate workflow contracts in workflows/contracts.py without
changing the editorial models; see [WORKFLOW_ORCHESTRATION.md](WORKFLOW_ORCHESTRATION.md).
Phase 2.7 adds provider-local OpenAISettings, OpenAIModelPolicy, ModelPricing,
BudgetLimits, RequestEstimate, and SpendingRecord without modifying any editorial,
generation, agent, or workflow contract. API strict-schema projection removes
defaults/URI format, requires all properties, and closes objects; local Pydantic
and relationship checks remain authoritative. Spending-only SQLite persistence is
separate from these in-memory models. See [OPENAI_PROVIDER.md](OPENAI_PROVIDER.md).
Phase 2.8 adds ProjectRecord metadata and SavedWorkflowRun(result, spending), with
an optional SpendingAssociation, in storage/contracts.py. The existing WorkflowResult
JSON and VideoProject aggregate validation reconstruct saved artifacts without
new artifact definitions. SQLite user_version tracks layout separately from JSON
schema_version. See [PERSISTENCE.md](PERSISTENCE.md).
Phase 2.9 adds SourceInput in production.py: required synthetic provenance,
verbatim-quotation excerpt kind, and a nonempty collection of unchanged Source
records. Each record needs excerpts and source IDs must be unique. Paraphrases
remain explicitly labeled notes, not quoted evidence. No existing agent, artifact,
provider, workflow, or storage contract changes. See
[CONTENT_PRODUCTION.md](CONTENT_PRODUCTION.md).

## Why Pydantic?

Pydantic is a Python library that reads type annotations and checks incoming data
against those types and additional constraints. For example, it can parse a UUID,
reject a missing narration field, and report that a source reference is unknown.
It also converts models to JSON and validates JSON back into models.

We selected Pydantic v2 because these handoffs need nested typed records, readable
validation errors, and JSON support. These needs now justify the project's first
direct runtime dependency. Standard-library unittest remains sufficient for tests.
See the [Pydantic model documentation](https://docs.pydantic.dev/latest/concepts/models/).

Use `uv sync --locked` to install the exact versions in uv.lock into `.venv`.
pyproject.toml declares compatibility (`pydantic>=2,<3`); the lockfile records the
resolved versions and hashes, including required transitive dependencies. This
keeps dependency setup reproducible without adding an application build step.

## A model is not a database table

A Pydantic model is an in-memory contract: it describes fields and validates a
particular object. It does not save records, run SQL, create foreign keys, or
provide transactions. A database table provides durable storage with its own
constraints and query behavior. The future SQLite schema may represent these
contracts across several tables. Phase 2.8 initially stores a complete validated
WorkflowResult snapshot in a workflow_runs row linked to projects. The Phase 2.7
spending ledger remains separate and stores only usage/reservations.

`VideoProject` is an aggregate: a collection of related artifacts checked
together. It can validate an entire project snapshot without storing it.

## Implemented models

All records inherit schema version `1.0`, reject extra fields, and are frozen.
Collections are tuples in Python and arrays in JSON. IDs are UUIDs; record IDs
default to a new UUID when omitted. Preserve existing IDs when passing artifacts
between steps. Required text is stripped of surrounding whitespace and cannot be
blank. Unknown schema versions are rejected; migrations are not implemented.

| Model | Main fields and rules |
| --- | --- |
| VideoProject | Topic, TikTok platform, optional description, and collections of briefs, script revisions, reports, and approval records. Validates relationships and project ownership. An empty new project is allowed. |
| Source | Title, HTTP(S) URL, publisher, optional publication date, required retrieval date, excerpts and/or notes. Publication cannot follow retrieval. Requires at least an excerpt or notes. |
| ResearchClaim | Statement and one or more distinct supporting source IDs. A reference records proposed support, not proven truth. |
| ResearchBrief | Project ID, summary, at least one source and claim. Source/claim IDs must be unique within the brief; each claim source ID must resolve there. |
| ScriptSegment | ID, positive integer sequence order, nonblank narration, positive finite estimated duration, and distinct claim IDs. Non-factual hooks may have no claim references. |
| VideoScript | Project ID, stable script ID, explicit positive integer revision, selected research brief ID, title, target duration, and nonempty segments. Segments must be ordered consecutively from 1 and have unique IDs. |
| FactCheckFinding | Claim ID, supported/unsupported/uncertain/contradicted status, rationale, distinct evidence source IDs, and optional recommended correction. Supported and contradicted findings require evidence IDs. |
| FactCheckReport | Project ID, exact script ID/revision, explicit review outcome, and findings. Each claim can have only one finding per report. Defaults to not_reviewed with no findings. |
| ScriptApproval | Project ID, exact script ID/revision, reviewer, timezone-aware approval timestamp, and optional notes. A record of an assertion only. |
| NarrationFinding | Exact assertion excerpt, classification, rationale, optional claim/source references, and correction. Uncited unsupported assertions need no invented claim ID. |
| NarrationSegmentReview | Segment ID, explicit reviewed/no_factual_assertions/not_reviewed status, rationale, and findings. |
| ScriptFactCheckReport | Existing research claim report plus narration segment reviews, supplied-evidence-only scope, and review notice. |

## How sources, claims, and script references connect

```text
ResearchBrief
  sources: source-A, source-B
  claims:
    claim-1 -> source-A
    claim-2 -> source-A, source-B

VideoScript (script-X, revision 1) -> selected ResearchBrief ID
  segment 1 -> no claim (a hook)
  segment 2 -> claim-1
  segment 3 -> claim-2

FactCheckReport -> (script-X, revision 1)
  findings -> narrated claim IDs + evidence source IDs

ScriptApproval -> (script-X, revision 1)
```

These labels illustrate relationships; actual IDs are UUIDs. One claim can cite
several sources, and one source can support several claims. The scriptwriter will
reference claim IDs instead of copying source records into each narration segment.
This preserves a path from narration back to the claim and its provenance.

ResearchBrief validates claim-to-source links. VideoProject validates links
between artifacts: scripts must select an existing brief, and segment claim IDs
must exist in that selected brief. A claim in another brief does not qualify.
Findings must concern claims referenced by that exact script revision and use
sources from its selected brief. A finding can cite a different source than the
claim's original support, for example to document contradictory evidence.

Standalone ScriptSegment, VideoScript, FactCheckFinding, FactCheckReport, and
ScriptApproval models cannot resolve IDs in artifacts they do not contain. Parse
the individual handoff for local validation, then validate a VideoProject snapshot
containing its dependencies before treating references as consistent. No I/O or
database lookup happens during model validation.

## Duration semantics

`VideoScript.target_duration_seconds` defaults to 75 and accepts values from 65
through 90, inclusive. Each segment's `estimated_duration_seconds` must be a
positive finite number. Numeric strings and booleans are rejected for durations;
booleans and numeric strings are also rejected for revision/order integers.

`script.estimated_speech_duration_seconds` sums the segment estimates. It is a
computed Python property, excluded from serialized JSON to avoid storing a second
total that could disagree with the segments. A draft estimate outside 65–90 is
allowed: the draft needs revision, not a false claim of readiness. The target is
independent of the estimate. No measured audio duration exists yet; it will need
an actual audio artifact in a later phase. Fixture estimates are invented values,
not timing estimates derived from the fixture's short placeholder narration.

## Fact-check outcome semantics

Finding statuses mean supported by cited evidence, lacking support, unresolved
uncertainty, or contradicted by cited evidence, respectively. They are supplied
review assertions; validation does not evaluate their truth.

| Report status | Required shape |
| --- | --- |
| not_reviewed | No findings. This is the default and never implies verification. |
| incomplete | Nonempty findings covering only part of the script's referenced claims. |
| needs_revision | Every referenced claim has a finding, with at least one unsupported, uncertain, or contradicted finding. |
| supported | Every referenced claim has a finding, and all findings are supported. |

Local report validation checks status/findings consistency and disallows duplicate
claims. VideoProject additionally checks coverage against the referenced script.
An empty report cannot be supported, even when a script has no claim references.
Coverage only includes declared references; the models cannot discover an
unreferenced factual statement hidden in narration.

## Approval identification without an approval workflow

An approval names `(script_id, script_revision)` and must reference an existing
revision in a VideoProject snapshot. Several revisions of the same script ID can
coexist. Duplicate `(id, revision)` entries are rejected. Adding revision 2 leaves
an approval for revision 1 attached to revision 1.

No code authenticates `approved_by`, enforces prerequisites, grants publishing
permission, prevents someone reusing an ID/revision for changed content in another
snapshot, or invalidates old approvals. These are future persistence/workflow
responsibilities. Frozen models help avoid accidental in-place changes but are
not a tamper-proof audit trail. A ScriptApproval is separate from final-video
approval; it does not approve a render that does not yet exist.

## JSON handoffs

Run this from the repository root after dependency setup:

```python
from pathlib import Path
from studioflow_ai.models import VideoProject

project = VideoProject.model_validate_json(
    Path("tests/fixtures/synthetic_pilot.json").read_text()
)
payload = project.model_dump_json(indent=2)
restored = VideoProject.model_validate_json(payload)
assert restored == project

# Individual artifacts can also be handed off as JSON.
claim_json = project.research_briefs[0].claims[0].model_dump_json(indent=2)
print(claim_json)
```

The claim output is synthetic:

```json
{
  "schema_version": "1.0",
  "id": "40000000-0000-4000-8000-000000000001",
  "statement": "SYNTHETIC claim: our imaginary slicer prepares movement instructions.",
  "source_ids": [
    "30000000-0000-4000-8000-000000000001"
  ]
}
```

Serialization turns Python UUIDs, dates, enums, and tuples into portable JSON
strings and arrays. Future agents can exchange that payload without sharing
Python objects; the receiver validates it before use. `model_dump(mode="json")`
returns a JSON-compatible dictionary, and `model_validate(...)` accepts a
dictionary. Validation errors reject malformed handoffs rather than silently
accepting misspelled fields. Use validated constructors at trust boundaries;
Pydantic's `model_construct` and `model_copy(update=...)` bypass normal validation
and should not be used to ingest external updates.

## Synthetic fixture and accuracy limits

The committed fixture uses the future pilot question, reserved `example.invalid`
URLs, explicitly invented excerpts/claims, and fictional review/approval records.
Its supported verdicts only exercise validation. No source was fetched, no claim
checked, no real human approval obtained, and no media produced.

Validation establishes data structure and referential consistency. It cannot
prove that a URL exists, an excerpt is genuine, a source is reliable, a cited
source supports the claim, or a reviewer actually checked it. Those require
source inspection, editorial judgment, and future human review processes.
See [CONTENT_GUIDELINES.md](CONTENT_GUIDELINES.md) for the evidence requirements.

The research worker requires explicit excerpts, not provenance notes alone, for
every cited source. Generated records must match authoritative supplied records.
Its ResearchResult labels simulation/synthetic inputs and always reports
not_fact_checked; validation does not create a FactCheckReport or approval.

ScriptwritingRequest requires a full ResearchResult, not an unlabeled bare brief.
ScriptwritingResult retains that authoritative input and the script, checks the
combined simulation/synthetic labels, and exposes script_review_status=unreviewed
and fact_check_status=not_fact_checked. Existing VideoProject validation resolves
script claim references against the actual supplied research. Valid references
do not establish that the narration faithfully represents those claims.

Provider segment estimates remain untouched. The worker separately reports word
count and a configurable pacing estimate, plus discrepancy warnings. Neither
estimate is measured audio or evidence that the draft is publication-ready.

Phase 2.5 preserves the legacy FactCheckReport's claim-only status rules. The
new wrapper's research_report can be supported while narration needs revision
or remains unreviewed. Use FactCheckingResult.review_complete and outcome for
combined review. Missing claim/segment coverage is explicit, and known blocking
findings are retained even when review is incomplete. Report identity applies
to an exact script revision; the full result preserves both upstream artifacts.

All legacy JSON inputs still validate. FactCheckFinding's new correction is
optional. New wrapper fields require updated readers; this does not imply older
strict schemas can read newly extended records unchanged.

## In-memory workflow contracts

WorkflowRequest extends ResearchRequest with script identity/revision and editorial
settings. WorkflowStatus represents pending/active stages and terminal editorial
or failed outcomes. StageExecution records succeeded, failed, or skipped work;
WorkflowEvent records ordered safe activity messages and timestamps.
WorkflowUsageSummary keeps actual/simulated known counts separate and identifies
unknown input/output/origin stages. No dollars are computed.

WorkflowResult stores one latest_artifact using existing composed worker results.
Its research/scriptwriting/factchecking properties expose available upstream work;
they are not duplicated in serialized JSON. It also validates stage completion,
artifact IDs/metadata, event ordering, terminal outcomes, usage, and provenance.
Successful pipeline execution is separate from human approval/publication, which
remain explicitly not_approved/not_authorized. Partial results survive failures;
unknown usage does not become zero, and skipped stages report no execution.
