# Architecture

## Phase 5.6B.2: creative quality

`visual/creative_checks.py` provides pure, configurable advisory checks from
composition animation windows and prepared narration/caption timing. Quality
reports globalize these findings and add timestamps; intact scene history supplies
explicit object bindings when present. Matching never guesses from shared labels.
Scene request building defaults to original versioned `scene-creative-v2` guidance,
with a v1 reconstruction option and unchanged artifact/output contracts. See
[CREATIVE_QUALITY.md](CREATIVE_QUALITY.md).

## Phase 5.6B.1: advisory visual-quality diagnostics

`visual/collisions.py` and `motion_checks.py` analyze composition geometry and
beat-derived animation windows. `render/frame_analysis.py` and
`motion_diagnostics.py` analyze decoded existing video. `quality_report.py` and
`contact_sheet.py` write new review artifacts through `scripts.review_diagnostics`.
They never modify production inputs or approval state. These are Python advisory
heuristics, separate from unchanged structural validators. See
[QUALITY_DIAGNOSTICS.md](QUALITY_DIAGNOSTICS.md) for scope and limitations.

## Phase 5.5D: generic production mastering and publication package

`render/production_master.py` checks a prepared production before mastering:
its visual binding, the live visual approval of a review revision, the review
MP4 and its audio content, and a Remotion-still PSNR spot check. It then runs
the unchanged Phase 4.4 `master_video` and re-verifies the master
independently. `render/publication.py` validates authored post metadata against
the research claims. It writes a package to `data/publication/<project>/<production>/`
with readiness gates, and the publication status is always `not_authorized`.
See [PUBLICATION_PACKAGE.md](PUBLICATION_PACKAGE.md).

## Phase 5.5C: versioned visual review editing

`visual/review_edit.py` applies explicit per-element edits to a completed
composition: an assembly or an earlier revision. Python validation and the
renderer validator (`renderer/tests/externalValidation.test.ts`) must both pass.
Revisions are written as append-only `review-revisions/` alongside the scene
store and re-derived from base + edits on load. `render/production.py` prepares
them as `review_revision` productions and provides storyboard-derived frame
windows for range review. See [REVIEW_EDITING.md](REVIEW_EDITING.md).

## Phase 5.5B: generic production rendering

`render/production.py` binds one current, integrity-checked visual result to its
storyboard, narration and captions. It verifies identities and frame-exact
storyboard timing, then writes an isolated
`renderer/public/prepared/productions/<project>/<production>/` manifest and audio
copy. `renderer/src/production/` validates that manifest in TypeScript. It renders
`VisualCompositionView` with the narration `<Audio>` and the existing `Captions`
as the `Production` composition. See [PRODUCTION_RENDERING.md](PRODUCTION_RENDERING.md).

## Phase 5.4.2: offline scene candidate repair

`visual/scene_repair.py` is invoked only by the explicit `scene-repair` command. It
loads the latest failed attempt's saved candidate, or a human-edited replacement,
and runs the unchanged validator. It then applies the `offline-repair-v1`
wording-preserving layout policy from `text_fit.py`. `scene_store.py` keeps
append-only `repairs/` versions verified by digest. An accepted repair's
`SceneResult` completes its source attempt in `selected()`/`latest()`, which
`scene_workflow.py` uses for continuation and assembly. No provider, credential or
ledger is touched. See [SCENE_REPAIR.md](SCENE_REPAIR.md).

## Phase 5.4: bounded sequential visual scenes

`visual/scene_agent.py` adds a one-scene provider call returning existing visual
elements and typed recurring-object bindings. `scene_workflow.py` coordinates
sequential generation and full deterministic assembly; `scene_store.py` saves
exclusive attempt records and versioned exports. Shared context carries channel
design, narrative, catalog and recurring objects; completed earlier scenes provide
bounded continuity summaries without repeating the upstream tree in the prompt.

All calls share one execution/budget UUID and the existing spending ledger. Initial
call ceiling equals scene count, with at most one explicit extra attempt per scene;
the $5 monthly/$0.50 operation allowances and original content-workflow three-call
default stay unchanged. Structural failures block; heuristic continuity/creative
warnings require human review. No scheduling, crash recovery or new renderer/schema.
See [SCENE_COMPOSITION_WORKFLOW.md](SCENE_COMPOSITION_WORKFLOW.md).

## Phase 5.3: storyboard to generic visuals

`studioflow_ai/visual/agent.py` adds VisualCompositionAgent using the existing
synchronous AIProvider and structured parser. Its typed request composes saved
StoryboardResult, reused StoryboardRequest context and exact narration-development
ApprovalRecord. The model chooses only title/scenes in existing visual contracts;
software supplies identity, timing outline, provenance and review status. Both the
full composition validator and generic renderer remain authoritative.

`visual/warnings.py` provides advisory heuristics; `visual/service.py` saves private
append-only execution artifacts beneath ignored data/, observes failures safely,
and checks one-request capacity. `scripts.visual_composition` exposes offline
plan/demo/show and explicitly live, single-call generation with the existing ledger.
The `Visual-composition` Remotion entry consumes exported props using existing
adapters. No competing renderer, workspace schema or orchestrator is introduced.
See [VISUAL_COMPOSITION_AGENT.md](VISUAL_COMPOSITION_AGENT.md). Earlier architecture
sections describe the foundations and milestones that this extension preserves.

## Current implementation

Phase 1 provides environment verification, standard-library tests, and project
documentation. Phase 2.1 adds nine Pydantic v2 data contracts in
`studioflow_ai/models.py`, a clearly synthetic pilot fixture, and contract tests.
Dependencies are declared in pyproject.toml and locked in uv.lock. See
[DATA_CONTRACTS.md](DATA_CONTRACTS.md) for the implemented validation boundaries.

`ResearchBrief` resolves claim-to-source references; `VideoProject` resolves
relationships across briefs, scripts, reports, and exact script approval
revisions. These are in-memory data contracts. Phase 2.2 adds the `AIProvider`
protocol, generation envelopes, deterministic `MockAIProvider`, provider errors,
and structured parsing in `studioflow_ai/providers/`. See
[AI_PROVIDERS.md](AI_PROVIDERS.md) for injection and offline examples.
Phase 2.3 adds the first specialized worker in `studioflow_ai/agents/`:
ResearchAgent receives an AIProvider and extracts a ResearchBrief from supplied
source excerpts. It checks returned sources against authoritative input records
and preserves simulation/not-fact-checked labels. See
[RESEARCH_AGENT.md](RESEARCH_AGENT.md). Phase 2.4 adds ScriptwritingAgent, consuming
the full ResearchResult and returning VideoScript plus provenance, review status,
and narration timing. A direct sequential demo connects both workers; see
[SCRIPTWRITING_AGENT.md](SCRIPTWRITING_AGENT.md). Phase 2.5 adds FactCheckingAgent,
with distinct source-support and narration review, explicit coverage, and a
deterministic editorial outcome. It consumes both actual upstream artifacts in
the three-worker demo; see [FACT_CHECKING_AGENT.md](FACT_CHECKING_AGENT.md).
Phase 2.6 adds ContentWorkflow in `studioflow_ai/workflows/`, using conventional
Python to coordinate the three workers with injected providers. It returns typed
state/stage/event records, safe partial failures, timing, and usage provenance;
see [WORKFLOW_ORCHESTRATION.md](WORKFLOW_ORCHESTRATION.md). Phase 2.7 adds an opt-in
OpenAI Responses adapter and spending-only SQLite ledger, described in
[OPENAI_PROVIDER.md](OPENAI_PROVIDER.md). Phase 2.8 adds WorkspaceRepository and
PersistentWorkflowService with terminal snapshot persistence, spending association,
CLI inspection, and artifact export; see [PERSISTENCE.md](PERSISTENCE.md). There is
no external workflow framework, checkpoint recovery, renderer, dashboard, independent
verification, or approval execution. No paid request was made during implementation;
the owner separately verified the Phase 2.7 live smoke connection.
Phase 2.9 adds production.py's SourceInput/preparation/reporting and the run_content
CLI, reusing these existing layers. Manually verified source input is versioned
under inputs/sources, distinct from synthetic fixtures. The command defaults to
dry-run; no live production execution occurred during implementation. See
[CONTENT_PRODUCTION.md](CONTENT_PRODUCTION.md).
The remaining production flow and components describe future work unless marked
as implemented.

## Local-first production flow (planned)

```text
Topic brief
    -> research with sources
    -> draft script
    -> fact check and revision
    -> storyboard and media plan
    -> narration and caption timing
    -> animated video render
    -> deterministic checks + editorial review
    -> human approval of the final artifact
    -> publishing assistance (later phase, separately authorized)
    -> analytics and strategy feedback
```

The future pilot topic is “How does a 3D printer know where to move?” Use a simple
sequential workflow first. A role is a responsibility and structured interface;
it does not require a separate process, model, or paid request. Combine roles in
one local workflow when that keeps the implementation clear and inexpensive.

## Reasoning versus deterministic software

| Reasoning or editorial work | Deterministic software responsibility |
| --- | --- |
| Propose research, explanations, and source-backed claims | Validate contracts and preserve source records |
| Draft or critique a script | Check required fields and compute timing estimates |
| Design a storyboard | Resolve assets and validate paths and metadata |
| Suggest a revision or next action | Authorize and persist allowed state transitions |
| Review clarity and visual intent | Run rendering, media probing, and file checks |
| Suggest cost-saving approaches | Estimate, reserve, record, and enforce spending |

Model output is untrusted input. It must not directly execute shell commands,
choose arbitrary file paths, approve publication, or mutate workflow state. Keep
provider adapters separate from workflow rules so providers can change without
rewriting the production process.

## Logical agent responsibilities

| Role | Responsibility | Intended handoff |
| --- | --- | --- |
| Researcher | Find reliable evidence and identify uncertainty | Research notes, source URLs, and claim references |
| Scriptwriter | Explain one mechanism clearly within the target duration | Narration script with claim references |
| Fact checker | Assess support, scope, and simplifications; flag uncertainty | Claim review, corrections, and unresolved questions |
| Storyboard designer | Map script beats to original explanatory animation | Scene descriptions, timing intent, and visual plan |
| Media coordinator | Plan asset acquisition, narration, and caption inputs | Asset manifest with rights records and production inputs |
| Quality reviewer | Assess clarity, factual integrity, accessibility, and coherence | Findings and revision recommendations |
| Content strategist | Propose useful topics and learn from past performance | Topic briefs and prioritized experiments |
| Analytics agent | Interpret authorized metrics and limitations | Performance summaries and hypotheses |
| Workflow manager | Recommend next work and summarize blockers | Structured proposals consumed by deterministic orchestration |

An automated fact checker is an additional review, not proof of truth. The human
editor resolves contested claims. The workflow manager role has no authority to
bypass validation, budget checks, or human approval.

The implemented ResearchAgent covers extraction from supplied excerpts only;
source discovery/retrieval remains future work. It makes one provider call and
reuses structured parsing. No generic agent base class or registry is introduced.
The implemented scriptwriter consumes its full ResearchResult, references claim
IDs, and carries upstream simulation and review metadata alongside the script.
Direct function calls demonstrate communication without an orchestration framework.
The fact checker consumes both complete upstream envelopes, rejects research
snapshot drift, and reviews every segment, including uncited narration. The new
report wrapper composes the unchanged claim-report semantics with narration reviews.
Software checks IDs/coverage and derives outcomes; AI supplies evidence judgments.
ContentWorkflow now controls the fixed research -> scriptwriting -> fact-checking
sequence. It is deterministic application code, not the planned AI workflow-manager
role. Operational failures stop execution and preserve the successful prefix.

## Components and boundaries

- **Python application:** orchestrates steps, configuration, validation, file
  management, retries, and cost accounting. Start with explicit functions and
  small modules in `studioflow_ai/`; do not create every future abstraction now.
- **Pydantic contracts (implemented in Phase 2.1):** validate structured research,
  script, review, and approval records. Include schema version, stable IDs,
  project identity, input references, and report statuses. Existing result envelopes
  carry execution metadata and run identity without duplicating editorial models.
- **SQLite (implemented through Phase 2.8):** projects and terminal workflow runs
  live in data/workspace.sqlite3 with validated WorkflowResult JSON snapshots.
  Foreign keys, transactions, immutable run IDs, and user_version protect storage.
  Phase 2.7's separate spending ledger remains the accounting authority. Full
  checkpoints, recovery, and approval execution remain future work.
- **JSON handoffs:** serialization and validation are implemented through
  Pydantic; actual handoffs run through ContentWorkflow. JSON inside SQLite holds
  versioned snapshots; exported files are inspectable copies, not another authority.
- **Text provider interface (implemented in Phase 2.2):** a synchronous protocol
  accepts GenerationRequest and returns GenerationResponse. Future consumers
  receive a provider through dependency injection. The offline mock uses queued
  outcomes and explicitly simulated usage. Structured parsing validates against
  an expected Pydantic contract; project aggregate validation remains separate.
  Phase 2.7 implements OpenAIProvider with official SDK/Responses, bounded output,
  disabled retries, schema projection, and safe usage/error mapping. The caller
  explicitly opts in and shares a persistent budget scope across workers. Mock
  behavior is unchanged; no live request was executed. TTS/alignment remain deferred.
- **Research worker (implemented in Phase 2.3):** ResearchRequest distinguishes
  provenance metadata from excerpt evidence. Persistent system instructions are
  a Python constant; task/source material is separate JSON data. ResearchResult
  contains the brief and selected usage/simulation metadata, without raw generation
  envelopes. Grounding rejects unknown sources, altered records, project drift,
  and citations lacking excerpts. This does not establish factual verification.
- **Scriptwriting worker (implemented in Phase 2.4):** one injected provider call
  returns VideoScript JSON. Existing aggregate validation checks the authoritative
  research relationship and claim IDs; exact requested script ID, revision, and
  duration target are enforced. The original ResearchResult is retained. A word
  count/pacing estimate complements the unchanged provider segment estimates;
  discrepancies flag a draft without truncation. Upstream simulation cannot be
  erased by a downstream provider's response flag. All scripts remain unreviewed.
- **Fact-checking worker (implemented in Phase 2.5):** one injected call returns
  ScriptFactCheckReport. Its research_report reuses FactCheckReport; narration
  findings are anchored to actual segment excerpts, with optional research links.
  Missing coverage is explicit; all known blockers require revision. Complete
  nonblocking review means ready for human review, never approval or certainty.
  Inputs are unchanged and simulation/synthetic provenance survives the full chain.
- **In-memory workflow (implemented in Phase 2.6):** ContentWorkflow constructs
  existing typed requests, passes actual worker outputs forward, and checks explicit
  state transitions. It retains one latest composed artifact tree and references
  available upstream results without extra top-level copies. Stage records/events
  support persistence and a future dashboard; no checkpoint resume exists yet.
  Provider observers preserve response metadata/usage before later content checks
  can fail, without retaining raw responses or prompts. Known actual/simulated
  token subtotals remain separate and unknown usage stays explicit.
- **Persistent workspace (implemented in Phase 2.8):** WorkspaceRepository owns a
  SQLite connection and validates snapshots on read/write. PersistentWorkflowService
  uses a provider factory to bind one budget UUID across a run, then persists the
  returned result or a safe unexpected-error partial result. Expected failures keep
  upstream work; storage failures retain an unsaved result without regenerating.
  CLI registration/inspection and UUID-based JSON export use the same repository.
- **Production command (implemented in Phase 2.9):** load typed supplied-source
  bundles, construct WorkflowRequest with editorial preferences, and validate model
  configuration without side effects in dry-run. Explicit live execution assigns
  providers through the existing persistent service's shared budget factory. The
  command reports existing artifacts and ledger amounts, not new orchestration or
  cost formulas. Synthetic input is blocked from this production path.
- **Narration (implemented in Phase 3.1):** studioflow_ai/narration loads an exact
  saved script revision, requires an append-only owner ApprovalRecord (narration
  scope only), synthesizes ordered segments through a NarrationProvider (local
  Kokoro-82M, or a fake one for tests), assembles narration.wav with the stdlib wave
  module, and records FFprobe-measured timing and provenance in narration.json. See
  [NARRATION.md](NARRATION.md).
- **StoryboardAgent (implemented in Phase 3.2):** studioflow_ai/storyboard verifies
  the saved script, approval and narration manifest, makes one AIProvider call for a
  time-free StoryboardDraft, then deterministically maps narration cues onto measured
  segment windows to produce a frame-exact Storyboard. It uses the channel style and
  a planned (not yet rendered) component vocabulary. See
  [STORYBOARD_AGENT.md](STORYBOARD_AGENT.md).
- **Captions (implemented in Phase 3.3):** studioflow_ai/captions recognizes each
  verified narration segment with local Whisper base.en word timestamps, aligns them
  character-by-character to the approved script (which stays authoritative), labels
  interpolated or mismatched words, and groups words into non-overlapping captions
  exported as captions.json and captions.srt. See [CAPTIONS.md](CAPTIONS.md).
- **Remotion renderer (foundation implemented in Phase 4.1):** studioflow_ai/render
  verifies the saved storyboard, narration and captions, and writes a derived manifest
  and audio copy to ignored renderer/public/prepared/current/. The independent
  renderer/ project (Remotion 4.0.549, React 19, TypeScript) validates that manifest
  at runtime. It composes the 1080 × 1920, 30 FPS pilot with word-timed captions.
  Phase 4.2 adds frame-based motion utilities, reusable graphics primitives and a
  typed registry from storyboard component types to those primitives. Hand-built
  pilot compositions (all six scenes since Phase 4.3, when the last three component
  types were added) render only through bindings that match the script and beat
  components. Anything else renders as a labeled placeholder. See
  [RENDERER.md](RENDERER.md).
- **Visual composition contracts (Phase 5.1):** studioflow_ai/visual defines typed
  compositions of the ten component types. Geometry is positioned in unit space,
  animations are beat-relative with no frame numbers, and a versioned catalog of what
  the primitives can draw is included. A deterministic validator checks them against
  the storyboard. The JSON Schema, catalog and renderer Zod schema are generated from
  the Pydantic models, and renderer/src/composition repeats the same rules. Since Phase
  5.2, renderer/src/composition also renders validated compositions generically. Adapters
  map each component type onto the existing primitives, and timing comes only from the
  storyboard outline. Invalid input fails the render. No agent exists yet. See
  [VISUAL_COMPOSITION.md](VISUAL_COMPOSITION.md).
- **FFmpeg / FFprobe:** media inspection and output validation. Their installed
  versions are checked. FFprobe measures narration audio (Phase 3.1). Since Phase 4.4,
  studioflow_ai/render/master.py masters the rendered MP4: two-pass `loudnorm`, video
  stream copy, verification of the encoded result, and a production manifest. See
  [MASTERING.md](MASTERING.md).
- **FastAPI / React:** optional future local management dashboard over the same
  application operations, after the command-driven production path works.

## Files and persistence

Keep code and editorial standards in Git. Keep local state, handoffs, downloaded
assets, audio, captions, renders, and logs under ignored `data/`. Current storage
uses data/workspace.sqlite3, a separate data/spending.sqlite3, and derived copies
under data/exports/<project UUID>/<workflow UUID>/. Isolated persistence demos use
data/demos/persistence/<demo UUID>/. Future media layouts are not implemented.
Large assets and generated media never belong in source control.

Spending reservations remain separately durable (`data/spending.sqlite3` when explicitly
initialized). Decimal USD strings, pricing snapshots, attempted calls, and unknown
usage survive restarts. No prompts or research content are persisted there.
Request estimates/reservations complement deterministic orchestration without
changing workers or granting editorial approval. They cannot guarantee a vendor
billing ceiling; schema validity and real-provider provenance cannot prove truth.

Use stable artifact IDs, schema versions, and provenance records rather than
depending on model prose. Write artifacts through a temporary file and atomic
rename; commit related state changes through SQLite transactions. A filesystem
write and database transaction are not one atomic operation, so persistence work
needs an explicit authority and recovery policy. SQLite is authoritative; export
failure does not undo a saved run. Full cross-file recovery, original-request
archival, and checkpoint resume remain future work. Current snapshots retain
completed artifacts and safe failures; no automatic retry/re-execution occurs.

## Review and cost gates (planned)

The deterministic application will permit only explicit state transitions. A
possible lifecycle is `draft -> researched -> scripted -> fact_checked ->
storyboarded -> media_ready -> rendered -> awaiting_review -> approved`. Rejection
or revision returns work to the relevant step. The exact state model will be
implemented and tested in Phase 5 for persistent production work. Phase 2.6 already
implements the smaller in-memory research/script/review lifecycle with failed,
revision_required, review_incomplete, and awaiting_human_review terminal states.
These states grant no approval or permission to publish.

Approval must identify the reviewed final artifact and its version or checksum.
Any change to script, narration, captions, or video invalidates the old approval.
An AI quality recommendation cannot substitute for a human approval record.
Publishing assistance must require that record and a deliberate user action.

Phase 2.1's `ScriptApproval` records an assertion about a specific script ID and
revision. It does not authenticate a human, check approval policy, invalidate
approvals, or grant permission to publish; those remain future workflow concerns.

Before any paid integration is enabled, use conventional software to estimate
and reserve request costs against a monthly budget, then reconcile actual usage.
Represent currency with decimal or integer minor units, not binary floating
point. Account for service subscriptions and fees; a provider error must not
silently erase a potentially incurred charge. Phase 1 implements none of this.

## Growth constraints

Start sequentially on one local machine. Add LangGraph only if branching,
checkpointing, and recovery needs outweigh its complexity. Add PostgreSQL when
concurrent users or deployment requirements exceed SQLite's needs. Add Docker
when reproducible deployment justifies it, with Apple Silicon compatibility
checked. These are future decisions, not foundation dependencies.
