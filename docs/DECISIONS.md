# Architectural decisions

This log records decisions made for the foundation. “Accepted” describes a chosen
direction; it does not mean every planned component is implemented. Revisit a
decision when evidence or requirements change, and record why.

## ADR-001 — Local-first, single-machine application

**Status:** Accepted; foundation only implemented.

Run locally on the available Apple Silicon Mac. This limits hosting expense and
keeps project artifacts inspectable. The tradeoff is finite memory, compute, and
availability; measure those limits before parallelizing production. No servers,
containers, or cloud infrastructure are needed for initialization.

## ADR-002 — Separate reasoning from execution

**Status:** Accepted; execution workflows deferred.

Agents produce structured proposals and content. Conventional software performs
validation, file operations, workflow transitions, rendering, and cost accounting.
This makes operational behavior testable and prevents model prose from granting
itself authority. Roles can share a model or run sequentially; separate agent
names do not justify separate processes or mandatory paid requests.

## ADR-003 — Python 3.12, standard library first

**Status:** Implemented in Phase 1.

Support Python 3.12 patch releases (`>=3.12,<3.13`), accepting the installed
3.12.16 rather than requiring exactly 3.12.13. Use `venv`, `unittest`, and
`subprocess` for the foundation. Phase 1 had no third-party runtime dependencies.
Phase 2.1 introduces Pydantic for actual structured contracts (see ADR-013).

## ADR-004 — Simple application layout without distribution tooling

**Status:** Implemented in Phase 1.

Use a flat `studioflow_ai/` package and run commands from the repository root.
`pyproject.toml` records metadata and compatibility; there is no build backend or
editable install requirement. The uv configuration marks it as a non-packaged
application; Phase 2.1 uses uv for dependency locking. A `src/` layout and build
backend can be introduced if distribution becomes necessary. The tradeoff is that
arbitrary working-directory imports are not supported; setup commands explicitly
use the project root.

## ADR-005 — SQLite state and JSON handoffs

**Status:** Accepted direction; not implemented.

Use SQLite as authoritative persistent workflow state and JSON for readable,
versioned agent handoffs. SQLite avoids a separate database server; JSON enables
inspection and replay. Keep large artifacts on disk and reference them from
state records. Define schema validation, migrations, and crash recovery when
persistence is introduced; do not create empty database abstractions now.

## ADR-006 — Remotion plus FFmpeg for future original animation

**Status:** Accepted direction; rendering deferred.

Use React and TypeScript with Remotion for programmatic explanatory scenes and
caption animation. Use FFmpeg for media processing and FFprobe for technical
checks. This favors reproducible original animation, but still requires creative
scene design and tool/license evaluation before production. No JavaScript
dependencies, renderer, or sample video are installed or generated in Phase 1.

## ADR-007 — Select Node 22 explicitly

**Status:** Implemented as version guidance and verification.

`.nvmrc` targets Node 22 and the verifier requires 22.x, with npm 10 or newer.
The inspected shell selected nvm Node 16/npm 8 despite Homebrew Node 22 being
installed. Use a session PATH override for the existing Node 22 installation;
do not alter global shell files or install another copy. Patch versions remain
flexible. Reassess the major version when actual renderer dependencies are added.

## ADR-008 — Local data is not source code

**Status:** Implemented ignore rules and data placeholder; workflows deferred.

Keep generated artifacts, handoff JSON, local databases, downloaded assets, and
logs under ignored `data/`. Track only its `.gitkeep` placeholder. Ignore `.env`,
virtual environments, caches, common credentials, and large media formats.
The tradeoff is that local workflow data needs a separate backup policy later;
Git will not recover it. Ignore rules do not replace reviewing staged changes.

## ADR-009 — Budget enforcement precedes paid providers

**Status:** Accepted policy; no paid integrations or enforcement implemented.

Monthly operating spend must remain strictly below $50 USD; plan against $45
including contingency. Prefer local tools. `.env.example` describes a future
ceiling, not an implemented safeguard. Before paid requests, require explicit
authorization and deterministic estimation, reservations, accounting, and
reconciliation. Provider selection, prices, and voice/model licenses are deferred.

## ADR-010 — Humans approve final artifacts

**Status:** Accepted policy; approval storage deferred.

Automated checks and editorial agents support a human decision. A human must
review and approve the final video before publication. Future approval records
must reference a particular artifact/version; revisions invalidate approval.
No publication action is implemented in Phase 1. Automatic publishing remains
outside the initial scope.

## ADR-011 — Defer infrastructure until there is a measured need

**Status:** Accepted; deferred components are absent.

Do not add LangGraph, PostgreSQL, Docker, or a dashboard to initialize the project.
Start with explicit Python control flow. Revisit orchestration frameworks for
complex branching/recovery, PostgreSQL for multi-user concurrency, Docker for
deployment reproducibility, and FastAPI/React for a proven management workflow.
This keeps the initial system understandable and inexpensive.

## ADR-012 — Verify real prerequisites without modifying the machine

**Status:** Implemented in Phase 1.

The verification script inspects its Python runtime and invokes version commands
for tools resolved from PATH. It reports paths, exits nonzero for failures, and
uses timeouts. Tests include a real environment smoke check and small failure
cases. Tests therefore require the documented local toolchain; this is intentional
for the foundation. Installation, media encoding, and API connectivity are not
part of verification.

## ADR-013 — Pydantic v2 contracts and uv dependency locking

**Status:** Implemented in Phase 2.1.

Use `pydantic>=2,<3` as the only direct runtime dependency. It provides typed
validation, JSON serialization, and validation errors without database or agent
infrastructure. Use the already-installed uv tool with the existing non-packaged
pyproject.toml and Python 3.12 `.venv`. Commit uv.lock for exact direct/transitive
versions and hashes; use `uv sync --locked` for setup. No packaging backend,
pytest, ORM, or AI SDK is needed. The Phase 1 verifier remains unchanged.

## ADR-014 — Immutable snapshots with aggregate reference validation

**Status:** Implemented in Phase 2.1.

Use one readable `models.py` module, UUID identities, schema version `1.0`, frozen
Pydantic records, tuple collections, and forbidden extra fields. JSON still uses
ordinary arrays and strings. Strip surrounding text whitespace and reject blank
required text, non-finite durations, and coerced integer revision/order values.

ResearchBrief owns sources and claims and resolves source references. VideoProject
is an in-memory aggregate that resolves scripts to briefs, segment claims within
the selected brief, findings to narrated claims and available sources, and report
or approval references to an exact `(script_id, revision)`. Standalone handoffs
validate local fields only; consumers must validate a complete aggregate for
cross-artifact integrity. This avoids duplicated nested research in every script
and report. A database is not required to validate relationships in memory.

## ADR-015 — Separate script targets, draft estimates, and measured audio

**Status:** Implemented in Phase 2.1; audio measurement deferred.

A script targets 75 seconds by default and accepts targets from 65 through 90.
Segments have positive finite duration estimates; the script's estimated speech
duration is computed from them rather than stored redundantly. Draft estimates
may fall outside the target range so a draft can be represented before revision.
They do not certify format readiness or measure speech. Measured audio duration
will belong to future audio artifacts and is not accepted in these contracts.

## ADR-016 — Explicit review outcomes and exact approval revisions

**Status:** Implemented as data validation only in Phase 2.1.

Findings distinguish supported, unsupported, uncertain, and contradicted claims.
Reports default to not_reviewed; empty findings cannot establish support. A
completed report must cover every claim referenced by its script revision;
partial coverage is incomplete. A supported report requires all findings to be
supported; needs_revision requires at least one unresolved finding. Evidence IDs
are required for supported and contradicted verdicts.

ScriptApproval requires the script ID, positive revision, reviewer identity, and
timezone-aware timestamp. A new revision does not inherit an old approval. These
records do not authenticate humans, enforce an approval process, or prove facts.
Synthetic fixture verdicts and approval records are explicitly fictional.

## ADR-017 — Structural text provider interface and offline injection

**Status:** Implemented in Phase 2.2.

Use a synchronous standard-library Protocol with one `generate` method and
separate Pydantic generation envelopes in `studioflow_ai/providers/`. Structural
typing permits adapters without base-class inheritance or shared SDK dependencies.
Future consumers receive an `AIProvider` argument rather than constructing a
vendor client. An abstract base class offers no needed shared behavior now.
The tradeoff is no runtime protocol/signature enforcement; validated envelopes
and behavioral tests define the boundary. Streaming, async, tools, and live
adapters are deferred. Pydantic remains the only direct runtime dependency.

## ADR-018 — Deterministic mock outcomes and honest usage provenance

**Status:** Implemented in Phase 2.2.

Consume a finite sequence of strings, response envelopes, or provider exceptions.
Record deep request snapshots, including failed/exhausted calls; exhaustion is
explicit. Responses always identify the mock and mark content/usage as simulated.
No prompts are executed, token counts estimated, external services called, or
retries attempted. Input/output counts may be unknown; compute a total only when
both are known. Keep the total out of serialized JSON. This supports future
accounting without claiming that simulation or missing usage represents real
charges. A ledger and deterministic spending controls remain prerequisites for
any separately authorized paid integration.

## ADR-019 — Safe provider errors and separate structured parsing

**Status:** Implemented in Phase 2.2.

Provider exceptions have fixed messages; rate limits and timeouts are potentially
retryable, while authentication, invalid responses, exhaustion, and unclassified
failures default to permanent. There is no automatic retry policy. Accept an
optional JSON-compatible schema dictionary in requests, generated from an existing
Pydantic model. Parse completed response content against the caller's expected
model, rejecting malformed JSON and validation failures. Preserve error locations
and type codes, omit input/context/validator messages, redact location names not
declared in the expected model's schema,
and retain no raw validation exception chain. The tradeoff is less diagnostic
detail to avoid exposing untrusted content. No JSON repair, schema dialect
translation, project lookups, factual verification, or approval workflow is added.
ResearchBrief local checks still run; cross-artifact checks remain an explicit
VideoProject validation step.

## ADR-020 — A small research worker with an injected provider

**Status:** Implemented in Phase 2.3.

Add ResearchAgent with synchronous `run(ResearchRequest) -> ResearchResult`.
Inject AIProvider; reuse GenerationRequest, ResearchBrief schema, structured
parsing, usage metadata, and provider errors. Make one call with no retries or
fallback. No base agent framework, workflow engine, SDK, or new dependency is
needed. Existing model and provider files are unchanged.

## ADR-021 — Supplied source records remain authoritative

**Status:** Implemented in Phase 2.3.

Require at least one source with excerpts. Metadata/notes alone do not qualify;
notes may contain disclaimers rather than evidence. Separate metadata and evidence
in task JSON. Generated sources may be a subset, but must match supplied normalized
records exactly. Reject unknown IDs, altered/missing provenance, project drift,
and citations without excerpts. Do not repair responses or drop invalid claims.
This requires faithful copying but catches provenance drift. Valid references
still cannot establish relevance or substantive factual support.

## ADR-022 — Separate prompts and preserve unverified/simulation labels

**Status:** Implemented in Phase 2.3.

Keep one persistent prompt as a Python constant in agents/prompts.py, avoiding
file-loading and template machinery. Serialize task/source inputs separately as
JSON and instruct the model to treat them as untrusted data. This separation does
not guarantee a future model's resistance to prompt injection.

Return the brief and selected execution metadata in ResearchResult, excluding raw
generation envelopes. Preserve provider/usage simulation labels, the explicit
synthetic-input flag, and fixed not_fact_checked status. Prefix the brief summary
with an unverified/simulation warning so bare exports retain visible context.
No source/claim text is rewritten. Input failures use fixed ResearchInputError;
output failures reuse InvalidResponseError with safe issue codes. Mock history
remains in memory and is not logged.

## ADR-023 — Scriptwriting consumes the complete research result

**Status:** Implemented in Phase 2.4.

ScriptwritingRequest requires ResearchResult rather than a bare brief so simulation,
synthetic-input, review, and upstream provider/usage metadata survive handoffs.
Return it unchanged in ScriptwritingResult. The script worker injects AIProvider,
calls once, and reuses VideoScript schema/parsing and VideoProject relationship
checks. Exact requested script ID, revision, and target duration are also enforced.
No shared agent framework or new dependency is justified.

## ADR-024 — Traceability and storytelling are separate responsibilities

**Status:** Implemented in Phase 2.4.

Extend the existing Python prompt module with storytelling instructions: an
accurate early hook, approachable explanation, coherent takeaway, and flexible
structure. Keep task/research input separate as untrusted JSON. Cite supplied
claim IDs in factual segments and allow non-factual transitions without citations;
at least one citation is required overall. Authoritative research cannot be replaced
through VideoScript output. Structural checks cannot assess claim fidelity,
originality, or uncited assertions. Scripts remain unreviewed/not fact-checked.

## ADR-025 — Preserve provenance and report independent timing estimates

**Status:** Implemented in Phase 2.4.

Distinguish provider_is_simulated (current response) from is_simulated (current
response OR upstream research). Synthetic-input status is inherited. Current
usage retains the current provider's simulation status; research usage remains
upstream. Prefix script title metadata with draft/simulation/synthetic and review
labels so bare exports retain context without changing spoken narration.

Retain provider segment estimates and separately report word count × 60 / WPM,
with a configurable initial default of 150 WPM. Warn outside 65–90 seconds or
when the text estimate differs from the target/segment total by more than ten
seconds. Do not truncate a draft to pass timing. Real audio timing is deferred.
Safe input errors contain no validation chains or serializer-warning payloads;
output failures reuse existing provider errors. No retries or fallbacks are added.

## ADR-026 — Compose research support and narration review

**Status:** Implemented in Phase 2.5.

Preserve existing FactCheckReport claim semantics and add ScriptFactCheckReport
with research_report and segment_reviews. NarrationFinding anchors an assertion
to its parent segment, with optional claim links so uncited assertions need no
fabricated research claim. NarrationSegmentReview distinguishes reviewed,
no_factual_assertions, and not_reviewed. FactCheckFinding gains only optional
recommended_correction. Legacy input payloads remain valid; new fields/wrappers
need updated readers. This avoids weakening required legacy claim IDs or mixing
research support with narration fidelity in a single verdict.

## ADR-027 — Coverage and editorial outcome are deterministic

**Status:** Implemented in Phase 2.5.

Validate known project/script/revision/claim/source/segment references, exact
narration excerpts, unique review IDs, and cited-claim coverage within reviewed
segments. Missing required claims/segments remain explicit. A supported inner
research report alone cannot pass the combined review. Any unsupported, uncertain,
or contradicted finding requires revision, including findings retained in an
unfinished segment. Otherwise incomplete coverage yields incomplete_review;
complete nonblocking review yields ready_for_human_review. Human approval and
publication authorization stay separate fixed negative statuses. AI still judges
support, detects assertions, and decides whether a segment is nonfactual.

## ADR-028 — Review applies to exact unchanged upstream artifacts

**Status:** Implemented in Phase 2.5.

FactCheckingRequest requires both complete upstream envelopes; independently
supplied research must equal the scriptwriting research snapshot, not just its
IDs. Revalidate input and preserve it unchanged. The reviewer makes one injected
provider call using the existing parser and safe errors, with no rewrite/retry.
Keep current usage provenance distinct from combined simulation, label synthetic
or simulated review unsuitable for publication, and state supplied-evidence-only
scope. Script revision changes require a new review; detecting dishonest reuse of
an unchanged ID/revision needs later persistence/content-identity controls.

## ADR-029 — Conventional Python coordinates one fixed workflow

**Status:** Implemented in Phase 2.6.

ContentWorkflow accepts one AIProvider per worker, constructs the existing agents,
and runs research -> scriptwriting -> fact checking once. Explicit states and typed
records make order/failures testable. No LLM manager or external framework is needed.
Terminal results preserve one latest composed artifact and expose earlier results
through properties, avoiding extra top-level copies. Repeated run() calls start
new runs, not checkpoint resumes. No editorial/worker contracts are changed.

## ADR-030 — Failures preserve partial work and remain distinct from findings

**Status:** Implemented in Phase 2.6.

Provider/agent input errors produce failed workflows, safe codes, and skipped
downstream stages. Completed upstream artifacts and stage records survive.
Factual outcomes map separately to awaiting_human_review, revision_required, or
review_incomplete, with no rewrites or loops. Unexpected bugs raise a safe
WorkflowExecutionError carrying a failed partial result; original exceptions are
available only for deliberate local debugging and never serialized/logged.
Fixed event messages and typed states support later monitoring without exposing
private exception content. Human approval/publication authorization stay negative.

## ADR-031 — Observe response metadata and measure elapsed time monotonically

**Status:** Implemented in Phase 2.6.

Wrap providers with a small metadata observer, retaining usage before agent content
validation can fail. No raw response/prompt is stored. Pre-response failures have
unknown usage/origin; skipped stages contribute nothing. Sum known actual and
simulated input/output counts separately, with explicit missing components and no
combined misleading total or dollar calculation. UTC wall time labels events;
monotonic time measures elapsed durations. A small clock protocol enables tests.
Persistent history, event streaming, scheduling, retries, and budget enforcement
remain future work.

## ADR-032 — Use the official synchronous Responses client behind AIProvider

**Status:** Implemented in Phase 2.7.

OpenAIProvider implements the unchanged Protocol; workers and ContentWorkflow
need no vendor logic. The official SDK is justified by the current integration
and locked to 2.54.0 (compatible range >=2.54,<3). Inject compatible fake clients
or an in-memory HTTP transport for all tests. Explicit live selection precedes
key access. Default model is gpt-6.1-terra, reasoning effort none; other models need
verified pricing and capability records. Unsupported temperature/effort settings
fail before calling. Use zero retries, bounded output, timeout, store=false,
no tools/background, default tier, and explicit cache mode without breakpoints to
avoid cache-write charges. No billable requests are part of this implementation.

## ADR-033 — Project strict schemas at the adapter boundary

**Status:** Implemented in Phase 2.7.

The API requires all object properties and closed objects; remove defaults,
convert const to enum, and remove only unsupported URI format. Preserve original
nullability and supported constraints. Reject unsupported constructs rather than
silently erasing them. Shared models, source grounding, coverage, revision checks,
and local parser stay authoritative. Completed raw JSON reaches the existing
observer/parser, preserving reported usage on later validation failure. Refused
and incomplete responses use existing non-success statuses; invalid envelopes
may have ledger usage without exposing stage metadata through this interface.

## ADR-034 — Persist spending reservations before any live generation

**Status:** Implemented in Phase 2.7.

A spending-only SQLite file uses atomic check-and-reserve transactions, Decimal
USD strings, stored pricing snapshots/source/date, and per-run attempted-call counts.
Defaults are $5/month, $0.50/run, 3 calls, 0 retries. Estimate serialized UTF-8 bytes
plus protocol headroom and bounded output. Disable caching/extras and restrict input
size for the verified standard Terra $1/$5 per-million rates (2026-12-11). Settle
complete known usage; retain conservative exposure for missing usage/errors/crashes.
Record overruns rather than hiding them. No secret/prompt/content storage, automatic
refunds, or ledger reset. Unknown old-month spending remains encumbered. Local limits
are not vendor billing guarantees. Provider instances share a budget UUID for one
workflow, currently separate from the orchestrator run UUID. Full artifact/workflow
persistence, correlation, reconciliation, and resume remain Phase 2.8 or later.

## ADR-035 — Store immutable terminal workflow snapshots in a small SQLite workspace

**Status:** Implemented in Phase 2.8.

Use built-in sqlite3 with projects and workflow_runs, foreign keys, parameterized
SQL, explicit transactions, and PRAGMA user_version=1. Complete WorkflowResult JSON
retains existing typed composition, revisions, events, usage, provenance, and
partial artifacts. Revalidate reads/writes with existing Pydantic models and
VideoProject aggregate rules; denormalized query metadata must match JSON.
Identical duplicate registration/saves are idempotent; conflicting IDs never
overwrite history. Whole snapshots keep initial storage simple, at the cost of
larger JSON and no SQL-level artifact queries/global revision catalog. Unknown
database versions/layouts fail closed without automatic migration or reset.

## ADR-036 — Wrap ContentWorkflow and keep failed saves distinct from failed generation

**Status:** Implemented in Phase 2.8.

PersistentWorkflowService calls the unchanged workflow once and persists normal
terminal results, including expected failures. On WorkflowExecutionError, save its
safe partial result then re-raise the original exception. Never store private debug
exceptions. A storage failure retains the unsaved run in WorkflowSaveError rather
than re-executing agents; a simultaneous unexpected workflow error receives that
safe persistence_error attachment and remains the raised error. No transaction spans
generation, and no interrupted-process checkpoints/resume are implied by terminal
snapshot persistence. SQL errors are translated after transaction unwinding so
private database messages cannot survive in public exception chains.

## ADR-037 — Correlate spending by reference without duplicating accounting

**Status:** Implemented in Phase 2.8.

Keep data/workspace.sqlite3 separate from data/spending.sqlite3. A provider factory
receives one budget UUID for all three workers; budget-bound providers must use that
UUID and the service's same ledger object. Save the mapping from content workflow
UUID to budget UUID and absolute ledger path atomically with the terminal snapshot.
The ledger remains authoritative with unchanged $5/$0.50/three-call defaults; no
second billing calculation/table or reassignment of existing smoke reservations.
This preserves ContentWorkflow's interface and independent provider injection.
Pre-terminal crashes may leave spending without a saved association; recovery and
cross-file reconciliation require a later milestone.

## ADR-038 — Export validated private copies and expose an offline inspection CLI

**Status:** Implemented in Phase 2.8.

CLI operations use the same repository, do not generate content, and do not create
missing databases during inspection. Project registration explicitly initializes
metadata only. UUID-derived export directories contain full existing result
envelopes plus a summary and only artifacts that exist. Stage files in a temporary
directory before rename; accept identical repeat exports and reject edited or
symlink-redirected copies. SQLite stays authoritative. Preserve synthetic/simulation,
review, and negative approval/authorization labels; export is not publication.
Demonstrations always use fresh isolated databases beneath ignored data/demos.

## ADR-039 — Version real supplied evidence separately from synthetic fixtures

**Status:** Implemented in Phase 2.9.

SourceInput composes unchanged Source records with explicit strict synthetic
provenance and a verbatim-quotation excerpt declaration. Require unique source
IDs and excerpts for every input record; provenance notes alone are insufficient.
Real inputs under inputs/sources are distinct from synthetic VideoProject fixtures.
Record manual access date/location, brief actual quotations, and separately labeled
paraphrases without invented publication dates or retrieval claims. Runtime loading
performs no HTTP retrieval. A valid declaration does not authenticate evidence;
human source review and supplied-evidence factual review remain necessary.

## ADR-040 — A dry-run-first production command reuses the existing pipeline

**Status:** Implemented in Phase 2.9.

scripts.run_content validates inputs/model settings and reports a plan without
key reads, SDK clients, storage writes, or reservations. Generation requires both
--provider openai and --live; known synthetic bundles are rejected. Editorial
preferences and pilot scope use existing WorkflowRequest fields, not a replacement
script or new prompt framework. The persistent service constructs the actual
three-worker sequence with one ledger/budget UUID. Give each worker an 8,192-token
output bound for structured artifacts; retain the existing $5/$0.50/three-attempt
limits, no retries, and no separately billed features. Downstream prompt estimates
remain per-request because upstream outputs do not exist before execution.

## ADR-041 — Report actual artifacts and ledger exposure without conflating approval

**Status:** Implemented in Phase 2.9.

Use existing export/repository functions and read existing ledger amounts for the
current budget scope. Show known usage cost separately from accounted exposure
and unknown reservations; never recalculate billing or include earlier smoke costs
in this run's total. Preserve all findings, explicit review completeness, duration
warnings, and negative approval/publication statuses. Revision/incomplete review
are normal editorial outcomes, while operational errors exit unsuccessfully.
Save partial results before safe reporting. If storage itself fails, emit the full
validated unsaved run for private manual recovery rather than repeating generation.

## ADR-042 — Local Kokoro narration behind an optional extra and a structural provider

**Status:** Implemented in Phase 3.1.

Use Kokoro-82M (Apache-2.0 code and weights, 24 kHz, grade-A `af_heart` American
voice) for free local narration within the budget. Isolate kokoro/torch/spaCy in the
`narration` optional extra, and lock `en_core_web_sm` so misaki never pip-installs at
runtime. A `NarrationProvider` protocol (`provenance()`, `synthesize()`) mirrors the
text-provider design. Kokoro is imported only inside its provider, which forces
`HF_HUB_OFFLINE=1` and refuses to run unless the files are already cached. The one
networked step is an explicit `download-model` command. Assembly uses the standard-library
`wave` module; FFprobe, already required by the environment, is the timing authority.

## ADR-043 — File-based append-only narration approvals without a workspace migration

**Status:** Implemented in Phase 3.1.

Workspace schema v1 deliberately refuses migration, and its tests pin the table
set. Owner approvals are therefore exclusive-create JSON files under
`data/approvals/<project>/`, never rewritten. Each one wraps the existing
ScriptApproval contract with the workflow ID, the SHA-256 of the saved script, the
narration-only scope and `not_authorized` publication. The VideoProject aggregate
validates the revision reference. Saved workflow snapshots keep `not_approved`,
because a workflow never grants approval. Approval requires an
`awaiting_human_review` workflow. Narration outputs are content-addressed by a
fingerprint of script, settings and model, and reused when intact. `--force`
supersedes the old output instead of deleting it. A SQLite approvals table can
replace the files later, through an explicit schema migration.

## ADR-044 — The model plans visuals; software owns time

**Status:** Implemented in Phase 3.2.

The StoryboardDraft schema contains no time fields. The model ties each beat to a
verbatim narration cue. Deterministic code maps cues onto FFprobe-measured segment
windows (each window keeps its trailing pause) at 30 FPS, rounding the total up so
the audio is never cut. It enforces one scene per segment, contiguous beats of at
least 0.4 s, and claim scoping (segment ⊇ scene ⊇ beat). It also flags visible text
that is absent from the narration and cited claims. Invalid output fails with fixed
codes, without repair or retry. Beat times are labeled word-proportional estimates.

## ADR-045 — One bounded live storyboard call per execution, traced before the request

**Status:** Implemented in Phase 3.2.

The live storyboard reuses OpenAIProvider and the existing spending ledger. The
budget scope is a new execution_id, under the $5 monthly and $0.50 limits, with
`max_calls_per_workflow=1`. execution.json links that ID to the project, workflow,
script hash and narration fingerprint before any request. A failure leaves
failure.json, and any reservation stays in the ledger. A further live run for the
same narration requires `--allow-another`. Results are files under ignored data/
rather than a new workspace table, which keeps workspace schema v1 unchanged.
StoryboardAgent lives in studioflow_ai/storyboard/ to avoid a narration → storage →
workflows → agents import cycle.

## ADR-046 — Whisper base.en for timing only; the approved script is the caption text

**Status:** Implemented in Phase 3.3.

Local `openai-whisper` (MIT code and weights) `base.en` provides word timestamps per
measured narration segment. It is an optional `captions` extra that adds five
packages and changes no existing version. Captions always show verbatim
approved-script tokens. Character-level alignment of normalized text (digits spelled
out) maps recognized timing onto script words, so splits and merges such as
G-code/"G code" and XYZ/"X Y Z" align. Unmatched words are interpolated and labeled.
Mismatches, extra words, low confidence and clamping are reported. `sync_status` is
`word_level_recognized` only when every word was fully recognized. Forced aligners
(e.g. WhisperX, MFA) were not added because of their extra dependencies and setup.

## ADR-047 — Verified-cache-only inference and content-addressed caption outputs

**Status:** Implemented in Phase 3.3.

`whisper.load_model` downloads missing models. StudioFlow therefore hashes
`base.en.pt` against the SHA-256 in the official URL before loading, and refuses
otherwise. Only `download-model` uses the network. Outputs live under
`data/captions/.../<narration fingerprint>/<caption fingerprint>/`, written through a
temporary directory. An intact identical output is reused, an edited one is refused,
and `--force` supersedes rather than deletes.

## ADR-048 — Prepared, verified copy as the only renderer input

**Status:** Implemented in Phase 4.1.

Remotion reads only `renderer/public/prepared/current/`, which is ignored by Git.
`studioflow_ai/render/prepare.py` reuses the storyboard input loader and the
storyboard and caption loaders. It cross-checks every identity field, the hashes and
total frames, copies the narration WAV through a temporary folder after a SHA-256
check, and swaps the folder into place. The renderer never touches `data/`, so
production files cannot be altered by preview work, and a failed check leaves the
previous preparation in place. The renderer validates the manifest again at runtime
with zod plus cross-field timeline checks. Two-sided validation keeps the Python and
TypeScript contracts honest without a shared code generator.

## ADR-049 — Vendored Inter fonts and original code-generated graphics

**Status:** Implemented in Phase 4.1.

Inter 400/600/700 Latin woff2 files from `@fontsource/inter` 5.3.1 (OFL-1.1) are
committed with their license under `renderer/public/fonts/` and loaded with
`@remotion/fonts`. This avoids Google Fonts runtime requests and keeps renders
deterministic offline. Scene graphics are original SVG driven by
`useCurrentFrame()`. Motion math is kept in pure, unit-tested modules. No stock
imagery is used.

## ADR-050 — Exact pins: Remotion 4.0.549, React 19, zod 4, TypeScript 5.9

**Status:** Implemented in Phase 4.1.

All `@remotion/*` packages are pinned to 4.0.549 and the lockfile confirms that every
transitive Remotion package matches. zod 4 matches Remotion's own zod-based
schema tooling (since 4.0.426). TypeScript stays on 5.9.3 rather than the new native
7.x line, for tooling compatibility. Vitest 5 requires Node 22.12+, which sets the
renderer's `engines` field. Remotion is source-available, not open source. It is free
for individuals and companies of up to 3 people, so the owner must confirm license
status before monetized publication.

## ADR-051 — Reusable primitives, honest registry, bound hand-built compositions

**Status:** Implemented in Phase 4.2.

The renderer has three layers: pure frame-based motion utilities; prop-driven React
and SVG primitives with no pilot content; and pilot compositions that hold all scene
geometry in local config files. The storyboard says *what* each beat shows but
carries no coordinates, so a generic "render any storyboard" engine would have to
invent geometry. Instead, a typed registry records which storyboard component
types have primitives. A tested check keeps it in step with Python's
`ComponentType`. Each composition declares a binding: script ID, scene ID, the exact
beat component sequence and minimum beat lengths. Anything that does not match
falls back to the labeled placeholder with its reason. Compositions read beat
windows from the manifest, so small retimings keep animation anchored to the
narration. The Python `renderer_status` stays `planned`, so the storyboard prompt
and its spec do not change. A Python-side status change can follow once the
storyboard agent should rely on it.

## ADR-052 — Global backdrop and position-matched scene continuity

**Status:** Implemented in Phase 4.2.

The channel backdrop is now rendered once by `Pilot` on the global frame, instead of
inside each scene. Its drifting dot grid is therefore continuous across scene cuts.
Scene 01's pixels are unchanged, which was verified byte-for-byte on stills.
Continuity between scenes comes from shared geometry rather than a transition
framework: Scene 02's final instruction-mark positions are exported and are where
Scene 03's marks begin, and one model profile drives the wireframe, the slice
contours and every layer.

## ADR-053 — Full component coverage without automatic composition

**Status:** Implemented in Phase 4.3.

All ten storyboard component types now have reusable primitives: `CodeSnippet`,
`MotionGraph` and `MechanicalIllustration` complete the set, supported by `Motor`
and `TimingTicks`. Rendering still requires a bound composition per scene. A
storyboard names *what* to show, not the coordinates, curves or worked examples, so
those stay explicit in pilot configs. The placeholder remains the visible fallback
for anything unbound or incompatible. Graph overlays read from a single profile
function: slope is its exact derivative and the coordinated move uses its exact
integral. The graph, the slope highlight and the animated move therefore cannot
contradict each other. The Python `ComponentSpec.renderer_status` values remain
`planned`, so the storyboard prompt and its spec are unchanged. Flipping them would
change future storyboard requests and is a separate, deliberate decision.
`checkBinding` takes an optional support predicate (default: the registry), so the
not-implemented path stays tested now that every type is implemented.

## ADR-054 — Two-pass loudnorm with video stream copy and a true-peak margin

**Status:** Implemented in Phase 4.4.

Mastering only touches audio. The video is stream-copied and checked by comparing
bitstream MD5s, so frames, timing and captions burned into the frames cannot change.
FFmpeg's `loudnorm` gives a standard EBU R128 two-pass measurement and correction
without new dependencies. Targets are configurable house settings. Because AAC
encoding can overshoot, the limiter aims 0.5 dB below the true-peak target, and the
*encoded* file is measured and verified. When linear gain would clip, `loudnorm`
falls back to dynamic normalization; this is accepted and recorded, not hidden. The
review MP4 is never written. Output goes through a temporary file, and
`--force` is required to replace an existing master. Music is out of scope.
`SoundtrackSpec` reserves an explicit, license-carrying, opt-in shape, and is
rejected until mixing and its review exist.

## ADR-055 — Pydantic-authoritative visual contracts with generated Zod and beat-relative timing

**Status:** Implemented in Phase 5.1.

**Single source.** Visual compositions are defined once, as Pydantic models.
- The JSON Schema, the component catalog and the renderer's Zod schema are generated
  from them, and committed so the renderer and a future agent prompt can read them
  without Python.
- The Zod generator handles only the schema subset in use and raises on anything else.
- Tests regenerate every file and fail on drift. Vitest converts the Zod schema back to
  JSON Schema and requires it to match the Pydantic schema constraint for constraint.

**Rules in both languages.** Cross-field rules cannot be expressed in JSON Schema, so
they are implemented in both languages with the same codes and catalog limits. A shared
corpus of invalid cases must produce identical codes on both sides.

**Rejected alternatives:**
- A hand-written Zod copy would drift.
- Runtime `z.fromJSONSchema` would lose static types.
- Generating Pydantic from JSON would lose the existing validation style.

**Timing.** Compositions contain no frames or seconds, only fractions of storyboard
beats, so a generated composition cannot change approved narration or video timing.

**Geometry.** Geometry is in unit space within one pixel box per element, so
safe-area containment is a single, uniform check.

**Safety.** Colors and type are channel roles and styles. Text is plain, with no markup,
templates, URLs or script schemes. Objects are closed, so no field can carry code.

**Catalog status.** The catalog reports `primitives_implemented` but
`generic_rendering: not_implemented`, which keeps the gap to a generic renderer explicit.

## ADR-056 — Generic renderer: thin adapters over existing primitives, validate-or-throw, beat-fraction execution

**Status:** Implemented in Phase 5.2.

**Adapters.** Each component type has one adapter that only translates: unit space to
pixels, and operation progress to primitive props. Drawing stays in `src/graphics`, so the
generic renderer and the pilot share one look and one implementation. The adapter table
is typed over `ComponentType`, so a new type cannot type-check without an adapter.

**Validate or throw.** A composition renders only after the full validator passes
against its storyboard outline. Failures throw `CompositionRenderError`, which aborts
Studio and CLI renders, instead of drawing a placeholder that could pass for finished
artwork.

**Timing.** The outline is the only timing source. Cumulative beat durations give the
frame windows, and steps are fractions of those windows.

**Execution semantics:**
- Several steps of one operation are averaged, so motion continues across beats without
  resetting.
- Highlights hand over multiplicatively, so there are no jumps.
- An element is visible from its first step until its exit ends.

These rules are written into the generated catalog for the future agent.

**Layer order.** Each element is a full-frame SVG canvas plus HTML overlay, painted in
layer order. This keeps the order correct across mixed SVG and HTML primitives, at the
cost of one SVG per element, which is acceptable at 12 elements or fewer.

**Primitive change.** One primitive gained an opt-in prop (`LayerStack.activeAmount`) for
continuous highlights. Pilot stills were verified byte-identical before and after.

## ADR-057 — Creative-only composition generation; authoritative assembly and unchanged validators

**Status:** Implemented in Phase 5.3.

VisualCompositionAgent consumes existing saved storyboard/context/approval contracts
through dependency injection. Rebuilding storyboard timing verifies exact script,
revision and narration identity. The model returns only title and existing typed
scenes; software assembles identity, timing outline, IDs, provenance and review status.
This avoids a competing schema and prevents model control of approved content.

Only the component union's disjoint literal-tagged `oneOf` becomes `anyOf` in the
API schema; the discriminator annotation is removed. Tags are checked against the
catalog. The existing strict provider projection handles required/default fields;
local discriminated parsing and full Python/TypeScript rules are unchanged.
Compact task JSON avoids repeating upstream artifacts and catalog property tables.
Instructions remain in the existing prompts module, with untrusted task data separate.

## ADR-058 — Bounded composition attempt, advisory warnings and append-only artifacts

**Status:** Implemented in Phase 5.3.

One attempt uses the existing ledger, a new execution/budget UUID, 8,192 output
tokens and zero retries, preserving $5 monthly/$0.50 operation allowances. A
conservative six-scene probe needs 14,688 output tokens including supporting elements,
exceeding the current bound. Block oversized live attempts; recommend a future
separately bounded scene-by-scene design rather than silently increasing limits.
No live call or new dependency is needed for this milestone.

Seven cheap creative warning types are advisory and separate from objective rule
failures. Validity does not establish visual quality, factual accuracy or approval.
Results remain pending human review, not fact-checked and not publication-authorized.

Save exclusive files under ignored data/visual-compositions with request/execution
records before generation and result.json last. Store renderer props as inspectable
copies, not a new renderer or database. Safe failures retain observed response usage
when available. Storage failure never reruns generation. No transactions across files,
checkpoint resume, quality agent or repair loops are implied. Production pilot media
and all earlier contracts remain unchanged.

## ADR-059 — Scene-local generation, shared operation budget and explicit finite replacement

**Status:** Implemented in Phase 5.4.

Generate one storyboard scene per provider call using existing VisualElement types.
The model returns only elements and optional declared recurring-object bindings;
software supplies scene identity, exact timing outline and canonical globally unique
element IDs. Compact shared narrative/catalog/tokens plus bounded earlier-scene
summaries provide continuity without copying the upstream tree into each prompt.
Full scene and assembled composition validation remain authoritative in both languages.

Use one shared execution/budget UUID for all scene calls. Initial attempted calls
are bounded by validated scene count. Permit one explicit regeneration grant per
scene, increasing that operation's ceiling by one, never beyond 2N. Keep the same
$0.50 total allowance and all previous reservations/costs; monthly allowance stays
$5 and the original content workflow keeps its three-call default. No automatic
retry, repair loop, new budget ID per replacement or global spending increase.

Save exclusive started/success/failure attempts before proceeding. Version assemblies
and retain the exact selected attempt IDs. A failed replacement cannot silently
fall back in a new assembly. Replacing an earlier scene does not regenerate later
ones, but stale recorded continuity dependencies warn. Structural errors block;
palette/component continuity and other quality heuristics remain advisory, never
fact checking or human approval. File locks serialize writers; multi-file crash
recovery and scheduling remain future work. No renderer or dependency changes.

## ADR-060 — Finite local text fitting, safe diagnostics and one explicit recovery exception

**Status:** Implemented in Phase 5.4.1.

Keep all existing Python/TypeScript rules and visual contracts authoritative. Add
catalog formulas and validator-tested examples, and safe error diagnostics containing
IDs, property, lengths, dimensions and fonts, never wording/prompts/SDK internals.
Only text-fit-only failures enter a finite local pass. Supported layout/style changes
must strictly reduce failures and introduce no new rule violations; revalidate the
whole scene. Preserve all words, tokens, references and timing, and record adjustments.
Unsupported/crowded configurations remain failures instead of truncation or font hacks.

Save schema-valid output candidates privately to avoid losing future diagnostic
material. The actual two failed LiDAR responses were never saved and cannot be
reconstructed. Do not fabricate a configuration as local recovery. Preserve old files.

Allow exactly one explicitly selected text-fit-only third attempt for one exhausted
scene per execution. Store a separate immutable grant tied to the two failed attempt
UUIDs; do not edit original metadata or reset costs. Use the original budget UUID,
$0.50 operation/$5 monthly limits and zero SDK retries. Normal scene and original
content-workflow call defaults stay unchanged. This is a bounded opt-in exception,
not a general retry loop or crash-recovery framework. No paid request is authorized
during implementation.

## ADR-061 — Explicit offline repair of saved scene candidates

**Status:** Implemented in Phase 5.4.2.

A saved, schema-valid failed candidate can be completed offline when an explicit
command asks for it. Provider calls are never the default remedy once the call
ceiling is nearly spent. The unchanged validators remain authoritative.
Deterministic repair is limited to the existing wording-preserving layout variants,
under a separate `offline-repair-v1` policy:

- It may reduce text failures alongside other violations, but never adds, hides or
  repairs them.
- It allows centred node widening beneath an overlay drawn in the identical box,
  because unit-space alignment is preserved.

Generation keeps `text-fit-v1` unchanged.

Storyboard coverage is never synthesised automatically. Choosing on-screen wording,
placement and emphasis, and dropping elements to stay within the 12-element
limit, are editorial decisions. Repair reports the exact beat requirement with
the storyboard's own text, and accepts only an explicit human-edited candidate.
New viewer-visible strings in such edits are flagged for fact review.

Repairs are append-only `repairs/{sequence}-{uuid}` versions:

- Digests pin the untouched source candidate and the repaired candidate.
- Records carry the change history.
- `result.json` exists only after full validation.

An accepted repair is a `SceneResult` linked to its source attempt. Its usage is
null, so tokens are never double counted, and it adds no attempt, ledger row,
reservation or call grant. Later explicit regeneration supersedes it without
fallback.

## ADR-062 — Generic production rendering with a single timing authority

**Status:** Implemented in Phase 5.5B.

Production videos render through one generic Remotion composition. It combines
the validated visual composition (`VisualCompositionView`), the hash-checked
narration copy and the existing `Captions` component. Topic-specific scenes,
geometry and logic are not allowed.

Preparation binds exactly one current, integrity-checked visual result to the
named storyboard, narration and captions:

- It verifies every identity.
- It requires outline beat durations to reproduce the storyboard's frames
  exactly. The storyboard, already derived from the measured narration, is the
  only timing authority, and nothing is retimed.
- It writes into a project- and production-specific folder. The manifest's audio
  path must be that folder's own copy, which closes the Phase 5.5A risk of stale
  `prepared/current` audio. The pilot's prepared folder is never written.

The renderer re-validates the same rules before any frame renders.

The output is a review preview. Structural validation does not establish visual
quality, so every beat is reviewed from the rendered MP4. Accepted composition
artifacts are never silently rewritten: corrections require versioned review
edits or explicitly authorised regeneration.

**Addendum: audio content, not stream presence.** An audio stream that FFprobe
accepts proves nothing about what it contains. Review verification decodes the
render and compares it with the hash-checked narration copy. It checks
audibility, level, envelope and waveform correlation, a frame-bounded offset,
completeness and speech under every caption.

The AAC review stays the mastering input. Editors whose embedded player lacks
AAC, such as VS Code's Electron FFmpeg, get a separate verified playback copy
with a bit-identical H.264 stream and MP3 audio. The AAC file is never replaced
or re-muxed.

## ADR-063 — Versioned review revisions of completed compositions

**Status:** Implemented in Phase 5.5C.

Corrections found by watching a review render are made as explicit, reasoned
edits to the elements of completed scenes. They are stored as append-only
revisions on top of a current assembly, or on an earlier revision. They are
never stored as new scene attempts, rewritten assemblies or regenerated content.

- **Outside the scene store.** Revisions live beside the scene store, not in it,
  so selection, continuation and spending accounting are untouched. The
  original assembly stays current, and its productions stay valid.
- **Integrity by re-derivation.** A revision stores its exact edit bytes and
  base checksum, and loading re-applies the edits. A stored composition that
  does not equal base + edits is refused, as is a base that changed or went
  stale.
- **Both validators gate acceptance.** The renderer's TypeScript validator runs
  through the declared vitest dev dependency. No new tooling is added, so the
  composition that is accepted is exactly the one the renderer will draw.
- **Editorial invariants are enforced.** Claim links, illustrative and
  qualification tags, and recurring-object elements cannot be dropped, and
  timing and identity cannot be edited. New visible text is flagged for fact
  review.
- **Approvals are separate.** Owner visual approval is a separate, single-use
  record bound to the composition checksum, and its publication field is a
  literal `not_authorized`. Publication, fact-checking, disclosure review and
  mastering remain independent gates.

## ADR-064 — Separate visual approval, mastering and publication authorisation

**Status:** Implemented in Phase 5.5D.

Any prepared production, whether an assembly or a review revision, is mastered
by the generic `scripts.production_package`. It wraps the unchanged Phase 4.4
`master_video`.

- **Bind before mastering.** The visual result must be the exact one the
  manifest was prepared from: result, composition and outline checksums, plus
  production id and kind. A review revision additionally needs a *live* owner
  visual approval matching its composition checksum. The approval snapshot
  inside the prepared manifest is not trusted.
- **Check the pixels, not just the metadata.** The review MP4 carries no
  embedded identity, so a Remotion still of each scene's mid frame is compared
  with the decoded frame. The threshold is PSNR ≥ 30 dB: matching renders
  measure 37–46 dB, and a different composition measures 20–24 dB.
- **Verify independently.** The master is re-measured with `ebur128` and
  compared against the narration for content, offset and coverage. The video
  stream must be bit-identical, and the review MP4 unchanged.
- **Separate root.** Packages live in `data/publication/<project>/<production>/`.
  `data/exports/` already holds Phase 2.9 workflow exports.
- **Three independent states.** Visual approval (owner, `visual_only`),
  mastering verification (tool) and publication authorisation (owner only) are
  separate states. Generated output always leaves `ai_disclosure`,
  `final_video_review` and `publication_authorization` blocking, and
  `publication.status` is always `not_authorized`. Post copy must contain the
  AI disclosure line verbatim, and every copy claim must map to an approved
  research claim.

## ADR-065 — Third-party development skills: pinned, local and never runtime prompts

**Status:** Implemented in Phase 5.6A.

Coding-assistant skills are development aids, separate from production-agent
instructions.

- **Pinned and verified.** Third-party skills are adopted only at a full
  commit, with a per-skill SHA-256 digest in `.claude/third-party-skills.lock.json`.
- **Markdown only.** `scripts.dev_skills` copies Markdown only, with git hooks
  disabled, and refuses a mismatched source or a modified install. No
  third-party installer or script runs.
- **Licence decides custody.** Skills without an explicit redistribution grant
  (the Remotion License) are installed into ignored folders, because this
  repository is public. Permissively licensed skills may be vendored with
  their notice when that is justified.
- **Project rules win.** The committed `studioflow-remotion-development` skill
  records where generic advice conflicts with StudioFlow: pinned dependencies,
  local fonts, contract-driven compositions, fixed storyboard timing (no
  overlapping `TransitionSeries` transitions) and no purchases.
- **Runtime stays closed.** Production agents never receive third-party skill
  text. Craft knowledge reaches them only as short, reworded prompt rules
  backed by validators or tests, under a versioned prompt change.

## ADR-066 — Advisory local diagnostics preserve production history

**Status:** Implemented in Phase 5.6B.1; stabilized 2026-12-15.

Analyze existing compositions and decoded video using standard-library Python and
FFmpeg. Write new timestamped reports/contact sheets; refuse existing output
folders. Diagnostics never approve, repair, regenerate or mutate productions.
Settled overlap intervals justify likely collisions; fade-only overlap and
panel overlays are informational heuristics. Scene cuts explain backdrop changes
in both visual and caption bands; intra-scene caption changes still require
caption boundaries. Flash analysis runs independently of cut classification.

Contact sheets paginate rather than forcing a single image or dropping samples
at 64 tiles. These Python advisory checks do not change structural validators or
claim TypeScript warning parity. See QUALITY_DIAGNOSTICS.md for their limits.

## ADR-067 — Advisory creative checks and explicit continuity identities

**Status:** Implemented in Phase 5.6B.2.

Extend quality reports, not composition contracts or validators. Infer narration
alignment only from exact visible-label token sequences in scene-local caption
words; lower confidence for estimated timing. Reading and density checks operate
on settled visibility windows. Whitespace alone is never a defect. Recover explicit
object bindings from validated selected attempts/revision history, never similar
labels. No bindings means no continuity verdict. Findings stay advisory.

Version original scene guidance as `scene-creative-v2`, retain v1 request
reconstruction, and preserve output schemas, identity, timing and spending guards.
Historical attempts do not record a guidance-version field; do not relabel them or
claim new guidance was used for their outputs. All prompt bytes continue through
the existing request estimator and reservation controls; no paid calibration.
