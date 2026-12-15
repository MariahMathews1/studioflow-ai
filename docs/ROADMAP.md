# Roadmap

Each phase has an observable completion gate. Plans below do not imply a working
implementation. The current assignment stops after Phase 5.6B.2 creative diagnostics and versioned scene guidance
([CREATIVE_QUALITY.md](CREATIVE_QUALITY.md)). Phase 5.6B.3 requires separate authorization. Both LogicFrame videos
have been published manually by the owner; the tooling never publishes.
Earlier milestone entries below record their historical scope and verification.
No billable API execution is authorized during implementation.

**Phase 1 status: complete (2026-12-11).** The local environment verifier passed
all six checks, and all four automated tests passed using `.venv` and the
documented Node 22 PATH. These foundation checks remain part of the full suite.

**Phase 2.1 status: implemented.** Nine Pydantic contracts, aggregate reference
validation, synthetic pilot fixtures, JSON handoffs, and focused unit tests are
present. Real research, scriptwriting, fact checking, and approval execution
remain unimplemented; Phase 2 as a whole is not complete.

**Phase 2.2 status: complete.** Provider protocol, validated generation envelopes,
deterministic offline mock, safe errors, usage reporting, and structured response
parsing are implemented. The full suite passes 69 tests (38 existing, 31 provider
tests), and environment verification passes all six checks. No live integration,
paid request, specialized agent, or real pilot research was implemented in 2.2.

**Phase 2.3 status: implemented.** ResearchAgent accepts typed topics and supplied
sources, calls an injected provider once, parses ResearchBrief output, checks
source grounding, and preserves simulation/not-fact-checked labels. The offline
demo uses synthetic material only. No real research has been verified;
scriptwriting and factual checking remained incomplete at the close of Phase 2.3.
The complete suite passes 97 tests (69 existing plus 28 research-agent tests),
including execution with socket/DNS entry points blocked. All six environment
checks pass with the documented Node PATH and Python virtual environment.

**Phase 2.4 status: implemented.** ScriptwritingAgent consumes a complete
ResearchResult and produces a structurally validated, unreviewed VideoScript.
The direct sequential demo runs both workers offline with synthetic fixtures.
Upstream provenance, exact revision/identity, claim traceability, and separate
duration estimates are covered by focused tests. No actual factual verification,
approval, live provider, or media generation is implemented; Phase 2 as a whole
remains incomplete.

Phase 2.4 verification: all 132 tests pass (97 existing plus 35 scriptwriting
tests), including offline demonstrations with socket/DNS entry points blocked.
The suite also passes with warnings treated as errors. All six environment
checks pass using the documented Python environment and Node PATH.

**Phase 2.5 status: implemented.** FactCheckingAgent consumes matching complete
research/scriptwriting artifacts and produces separate research/narration reviews.
Reference validation, explicit coverage, revision identity, provenance, and outcome
derivation are deterministic. The three-worker offline demo shows complete
nonblocking review and an unsupported uncited assertion requiring revision.
Verdicts are synthetic; no real pilot verification or human approval is complete.

Phase 2.5 verification: all 171 tests pass (132 earlier tests plus 39 new tests),
including offline socket/DNS blocking and warnings-as-errors checks. All six
environment checks pass, and all three demonstration commands return valid JSON.

**Phase 2.6 status: implemented.** ContentWorkflow coordinates the existing workers
with separate injected providers and typed state, stage, event, and usage records.
It preserves completed artifacts on failure and maps review outcomes to explicit
next actions. The offline demonstration includes positive review, required revision,
incomplete coverage, and a scriptwriting provider failure. Persistence, resume,
scheduling, retries, paid calls, and human approval execution remain absent.

Phase 2.6 verification: all 206 tests pass (171 earlier plus 35 workflow tests),
including warnings-as-errors and socket/DNS blocking. All six environment checks
pass. The three earlier demonstrations and the workflow demo return valid JSON;
the workflow additionally provides readable summaries for all four outcomes.

| Phase | Milestone | Completion criteria |
| --- | --- | --- |
| 0 | Business and project foundation | Record audience, niche, budget, format, editorial standards, and pilot question. Treat audience demand and economics as hypotheses until measured. |
| 1 | Development environment and project initialization | Repository structure and shared assistant instructions exist; charter, architecture, roadmap, decisions, and guidelines are documented; Python 3.12 environment exists; ignore rules and config template exist; all six environment checks and automated smoke tests pass. |
| 2 | Research, scriptwriting, and fact checking | Define Pydantic contracts and validated JSON handoffs. Produce a source-backed pilot research brief, script, claim review, and resolved corrections. Record human review of the script. Test invalid inputs and revision paths. |
| 3 | Narration, captions, and visual assets | Select and document suitable local or budgeted tools. Produce reviewed pilot narration, timed captions, storyboard, and licensed/original asset manifest. Check pronunciation, timing, rights, and local resource needs. |
| 4 | Render one complete video | Produce one reviewable 1080 × 1920, 9:16, 30 FPS, approximately 65–90 second pilot using original animation, narration, and animated captions. Validate technical properties with FFprobe and complete human editorial/visual/audio review. Publishing is not required. |
| 5 | Persistent multi-agent orchestration | Add SQLite state, explicit transitions, artifact provenance, bounded retries, resumable execution, and versioned human approval. Demonstrate failure recovery without duplicated paid work. Test cost accounting and spending guards before enabling paid providers. |
| 6 | Management dashboard | Add a local FastAPI/React interface for inspecting projects, evidence, artifacts, costs, failures, and review decisions. Dashboard actions use the same application rules; no approval bypass. |
| 7 | TikTok publishing assistance and analytics | Verify current platform rules and permitted integration options. Require explicit human approval of the final artifact and deliberate publishing action. Record publication metadata and collect authorized analytics with traceable definitions. |
| 8 | Automation, optimization, and scaling | Measure bottlenecks, quality, and unit cost over repeated runs. Improve caching, scheduling, and production efficiency while retaining human approval and staying below the budget. Introduce additional infrastructure only for demonstrated needs. |

## Phase 1 review checklist

- Inspect the empty repository and installed development tools.
- Establish a small directory structure with one Python application package,
  scripts, tests, documentation, and ignored local data.
- Create README.md, AGENTS.md, and CLAUDE.md.
- Document the project charter, architecture, roadmap, decisions, and content rules.
- Add .gitignore, .env.example, .python-version, .nvmrc, and pyproject.toml.
- Create `.venv` using Python 3.12 without third-party runtime dependencies.
- Run `python scripts/verify_environment.py` with the selected toolchain.
- Run `python -m unittest discover -s tests -v` successfully.
- Inspect the final Git changes and confirm the virtualenv and generated state
  are ignored. Do not create a commit as part of initialization.

Completion evidence is recorded in the handoff report after the checks run.
This checklist defines the gate; it does not claim that future phases are done.

## Cross-phase gates

- Keep AI reasoning separate from deterministic workflow operations.
- Require explicit authorization and working cost controls before paid calls.
  If a provider is introduced before Phase 5, implement its budget controls then.
- Keep monthly operating spend strictly below $50 USD; target a $45 planning cap.
- Validate originality, evidence, asset rights, and AI disclosure before release.
- Preserve human review and approval before every publication. Approval applies
  to a particular final artifact and must be renewed after revisions.
- Do not expand to other platforms, unattended publishing, or unnecessary
  infrastructure as part of completing these milestones.

## Phase 2.1 completion criteria

- Add Pydantic v2 to pyproject.toml and lock its dependencies for `.venv`.
- Implement VideoProject, Source, ResearchClaim, ResearchBrief, ScriptSegment,
  VideoScript, FactCheckFinding, FactCheckReport, and ScriptApproval.
- Validate provenance structure, positive estimates, target duration constraints,
  local/cross-artifact references, report coverage/status, and script revisions.
- Support JSON serialization and validated deserialization without provider code.
- Include visibly synthetic printer fixtures, not purported verified research.
- Test successful construction, missing/invalid fields, references, durations,
  review outcomes, JSON round trips, and approval revision identification.
- Run all Phase 1 and Phase 2.1 tests. Explain the contracts in
  [DATA_CONTRACTS.md](DATA_CONTRACTS.md) and record the decisions.

## Phase 2.2 completion criteria

- Define a provider-independent synchronous interface with dependency injection.
- Validate GenerationRequest, GenerationResponse, and TokenUsage with Pydantic.
- Represent unavailable usage honestly and label mock responses/counts simulated.
- Implement configurable sequential mock outcomes, isolated request history,
  exhaustion, and simulated failures without network access.
- Classify safe provider exceptions as potentially retryable or permanent;
  implement no automatic retries.
- Parse structured JSON against existing contracts; reject malformed/schema-invalid
  responses and keep aggregate validation and factual verification separate.
- Test all provider behavior and existing contracts; run environment verification.
- Document architecture, examples, limitations, and future adapter requirements
  in [AI_PROVIDERS.md](AI_PROVIDERS.md). Add no dependencies or live integrations.

## Phase 2.3 completion criteria

- Add a small agents package and inject the existing AIProvider protocol.
- Validate research context and require excerpt evidence, not metadata alone.
- Separate system instructions from untrusted JSON task/source data.
- Include ResearchBrief schema information and reuse structured response parsing.
- Reject unknown IDs, altered source records, missing evidence, and project drift.
- Preserve usage and simulation metadata; never imply factual verification.
- Reuse safe errors; add no retries, fallbacks, paid calls, or live tools.
- Demonstrate the synthetic pilot with `.venv/bin/python -m scripts.demo_research`.
- Keep all 69 existing tests passing and add focused research/offline tests; run
  the complete suite and environment verification. Document behavior and limits
  in [RESEARCH_AGENT.md](RESEARCH_AGENT.md).

## Phase 2.4 completion criteria

- Add an injected ScriptwritingAgent with typed request/result contracts.
- Consume full ResearchResult artifacts and preserve upstream provenance.
- Keep system storytelling instructions separate from task/research JSON.
- Reuse VideoScript schema/parsing and aggregate relationship validation.
- Enforce exact requested script ID/revision/target and known research claims.
- Keep research authoritative, scripts explicitly unreviewed/not fact-checked,
  and simulation/synthetic labels visible across provider boundaries.
- Report narration word count and pacing estimates separately from segment
  estimates and future audio measurements. Flag discrepancies without truncation.
- Demonstrate ResearchAgent -> ResearchResult -> ScriptwritingAgent -> result via
  `.venv/bin/python -m scripts.demo_scriptwriting` with no network or paid calls.
- Preserve all 97 existing tests, add focused scriptwriting/handoff tests, and run
  the entire suite and environment verifier. See
  [SCRIPTWRITING_AGENT.md](SCRIPTWRITING_AGENT.md).

## Phase 2.5 completion criteria

- Add an injected FactCheckingAgent with typed request/result contracts.
- Preserve complete upstream artifacts and reject mismatched project/research/
  script/revision identities or insufficient evidence.
- Evaluate claim support and narration fidelity, including uncited segments.
- Extend shared contracts additively for narration assertions and review coverage.
- Reuse structured parsing; reject invented references or assertion excerpts.
- Derive ready_for_human_review, revision_required, or incomplete_review without
  dropping findings. Never equate completion or support with human approval.
- Preserve current usage provenance and all upstream simulation/synthetic labels.
- Demonstrate actual three-worker handoffs with no network, paid calls, or rewrite.
- Keep all 132 earlier tests passing; run new tests and environment checks. See
  [FACT_CHECKING_AGENT.md](FACT_CHECKING_AGENT.md).

## Phase 2.6 completion criteria

- Add ContentWorkflow using ordinary Python and independent provider injection.
- Validate workflow input and pass actual typed artifacts through all three workers.
- Enforce explicit states and record successful/failed/skipped stages plus safe events.
- Preserve completed artifacts and distinguish operational failures from findings.
- Record UTC timestamps/monotonic elapsed durations with a controllable test clock.
- Preserve usage from observed responses, including validation failures; separate
  known actual/simulated counts and make unknown usage explicit.
- Keep provenance, duration warnings, and negative approval/authorization statuses.
- Demonstrate all four terminal paths via `.venv/bin/python -m scripts.demo_workflow`.
- Preserve all 171 existing tests and run the complete suite, verifier, and earlier demos.
  See [WORKFLOW_ORCHESTRATION.md](WORKFLOW_ORCHESTRATION.md).

## Remaining Phase 2 work after separate authorization

Use the contracts to develop a real source-backed research brief, script, and
claim review for **“How does a 3D printer know where to move?”** Real API execution
and manually supplied real evidence require separate owner action. Phase 2.8 saves
terminal project/workflow history; neither workspace nor spending storage supports
interrupted-process resume. Independent verification, automatic revisions,
approval execution, external frameworks, scheduling, and media production remain
outside Phase 2.9. Primary sources are now manually prepared and the first live
supplied-evidence workflow command is implemented; its genuine generation and
editorial evaluation remain separate owner actions.

## Phase 2.7 completion criteria

- Implement official SDK Responses adapter behind the existing synchronous protocol.
- Explicitly bound output, disable retries/tools/storage, and check model parameters.
- Project supported strict schemas without changing local business validation.
- Map safe errors, refusals/incomplete output, actual model/request ID, and usage.
- Verify standard Terra pricing; reserve Decimal USD in a durable spending-only
  ledger ($5 monthly, $0.50 workflow, 3 calls by default). Unknown usage stays held.
- Keep mock execution/default smoke dry-run credential-free and offline. Require
  explicit provider/live selection for one bounded owner-run smoke request.
- Preserve all 206 existing tests; test fake clients, SDK serialization, budgets,
  restarts, error secrecy, and workflow compatibility. Run verifier and offline demos.
- Document secure credential entry and local accounting limitations in
  [OPENAI_PROVIDER.md](OPENAI_PROVIDER.md). Do not execute any paid request.

**Phase 2.7 status: implemented.** OpenAI SDK 2.54.0, Responses adapter, strict-schema
projection, usage/error mapping, spending reservations, and opt-in smoke command
are present. No live model availability, actual generation, or billing was tested.
Verification: **264 tests pass** (206 existing + 58 new), including warnings treated
as errors and offline SDK transport tests. All six environment checks pass
(Python 3.12.16, Node 22.24.0, npm 10.9.9, Git 2.39.2, FFmpeg/FFprobe 9.1).
All four existing demonstrations and the new dry-run smoke command pass. Locked
dependency synchronization succeeds offline. No real credentials were inspected.

After Phase 2.7, the owner reported successful live structured smoke validation:
gpt-6.1-terra, 71 input / 17 output tokens, settled local cost $0.000156 against
estimate $0.002416. This verifies that connection test only; its live spending
history is untouched by Phase 2.8.

## Phase 2.8 completion criteria

- Add a built-in SQLite repository for projects and immutable terminal workflow
  snapshots, foreign keys, transactions, validated JSON, and schema versioning.
- Register/get/list projects; save/load/list/latest runs; expose existing composed
  research/script/fact-check results after restart. Reject conflicting duplicates.
- Wrap ContentWorkflow without changing its interface; save success, expected
  failures, and safe unexpected-error partial results without automatic re-execution.
- Bind provider factories to one shared budget UUID/ledger and persist the mapping;
  retain the existing spending ledger as sole local accounting authority.
- Export only available artifacts under ignored data; preserve all provenance and
  approval gates. Add an offline inspection/registration/export CLI.
- Demonstrate success, partial failure, close/reopen, and export using isolated
  synthetic printer data. Do not touch production files or execute live requests.
- Preserve all 264 existing tests and add persistence/failure/association/export
  tests; run the full suite, environment verifier, all offline demos, and smoke dry-run.
- Document behavior/tradeoffs in [PERSISTENCE.md](PERSISTENCE.md). Add no dependency,
  ORM, migration framework, dashboard, checkpoints, or approval workflow.

**Phase 2.8 status: implemented.** Repository, persistent execution service, explicit
spending references, CLI, and isolated persistence demonstration are present.
Verification: **315 tests pass** (264 existing + 51 persistence tests), with warnings
treated as errors. All six environment checks pass (Python 3.12.16, Node 22.24.0,
npm 10.9.9, Git 2.39.2, FFmpeg/FFprobe 9.1). All five offline demonstrations,
workspace inspection/export commands, and the OpenAI smoke dry-run pass with
network access/live client creation blocked. Locked offline dependency sync passes;
pyproject.toml and uv.lock are unchanged. No live API requests, credential inspection,
or production spending-history changes were performed in Phase 2.8.

## Phase 2.9 completion criteria

- Manually verify the four supplied original primary-documentation pages and
  prepare real Source records with brief quotations, provenance, and labeled notes.
- Add a reusable typed SourceInput format and a production CLI using existing
  providers, ContentWorkflow, persistence, exports, and ledger without a new framework.
- Default to a no-write/no-key/no-API dry-run; require explicit provider/live
  selection, known model pricing, and non-synthetic evidence for live production.
- Deliver pilot scope/storytelling preferences as task data, including 75 seconds,
  150 WPM, approximately 170–185 words, and qualified FDM/FFF explanations.
- Bound each structured response to 8,192 output tokens and preserve existing
  $5 monthly / $0.50 workflow / three-attempt / zero-retry safeguards.
- Report saved artifacts, stage status, findings/completeness, narration timing,
  known token usage, ledger-derived amounts, and unresolved reservations.
- Preserve all 315 tests, add fake-client production tests, and run environment,
  existing offline demos, smoke dry-run, and production dry-run. Make no real calls.
- Document exact owner-run commands in [CONTENT_PRODUCTION.md](CONTENT_PRODUCTION.md).

**Phase 2.9 status: implemented.** All four sources were accessible and checked on
2026-12-12. The production command is prepared and tested offline; no genuine
production narration or factual-review result was generated during implementation.
Verification: **342 tests pass** (315 existing + 27 production-command tests), with
warnings treated as errors. All six environment checks pass (Python 3.12.16,
Node 22.24.0, npm 10.9.9, Git 2.39.2, FFmpeg/FFprobe 9.1). All five offline demos,
the OpenAI smoke dry-run, and the production dry-run pass with network access and
real SDK clients blocked. Locked offline dependency sync passes; dependency files
are unchanged. No billable calls, credential inspection, or existing live spending
history changes were performed during Phase 2.9 development.

## Phase 3.1 completion criteria

- Verify Kokoro-82M documentation, Apache-2.0 licenses, Python 3.12 and macOS ARM64
  compatibility; keep Kokoro/PyTorch in an optional `narration` extra.
- Add a small narration provider interface, a local Kokoro implementation and a
  fake provider; existing workflows and tests never load the speech model.
- Record append-only owner approval of an exact saved script ID/revision/content
  hash using ScriptApproval, scoped to narration development only.
- Require that approval, synthesize ordered segments verbatim, assemble
  narration.wav, measure with FFprobe, and record timing, voice, speed, model
  provenance, AI-generation labels and paths in narration.json under ignored data/.
- Reuse identical successful output unless --force; report the 65–90 s fit without
  truncation; separate the one networked model download from offline inference.
- CLI: plan, approve, approvals, download-model, sample, generate. See
  [NARRATION.md](NARRATION.md).

**Phase 3.1 status: implemented.** Verification: **366 tests pass** (342 existing +
24 narration tests) with warnings treated as errors; all six environment checks
pass; plain `uv sync --locked` is unchanged in effect. The locked narration extra
imported cleanly in a throwaway Python 3.12 arm64 venv. No model weights were
downloaded, no speech was synthesized and no paid calls were made during
implementation. The owner generates the pilot narration separately. Captions,
storyboard, assets, rendering and publishing remain Phase 3+/4 plans.

## Phase 3.2 completion criteria

- Add StoryboardAgent on the existing AIProvider pattern, with typed Pydantic
  storyboard contracts: scenes, segment references, beats, animation, on-screen
  text, graphic elements, layout, motion, transitions, assets and claim references.
- Load and verify the exact saved script, approval and narration manifest: project,
  workflow, revision, script hash, narration fingerprint and audio hashes.
- Use measured narration as authoritative. Deterministic code tiles the full audio
  timeline, including pauses, with no gaps, overlaps or out-of-range times.
- Define the channel style and a 10-component vocabulary, all marked planned (no
  renderer implemented).
- Allow one explicitly authorized, bounded, zero-retry live request through the
  existing spending ledger under a separate execution ID. Dry-run, mock demo and
  inspection CLI. See [STORYBOARD_AGENT.md](STORYBOARD_AGENT.md).

**Phase 3.2 status: implemented.** Verification: **386 tests pass** (366 existing +
20 storyboard tests) with warnings treated as errors; all six environment checks
pass. The pilot dry-run passes every identity check and tiles 2,194 frames
(73.125 s audio). Its estimated maximum request cost is $0.061. No paid request was
made. The existing narration, workspace and spending ledger were not modified. The
Remotion renderer, captions, asset production and publishing remain future work.

## Phase 3.3 completion criteria

- Evaluate Whisper base.en against Python 3.12, ARM64 and the Kokoro/PyTorch extra.
  Add it as an optional, purely additive `captions` extra.
- Verify the narration manifest, audio hashes, script identity and revision, and
  the approval.
- Recognize each measured segment locally with word timestamps and offset by its
  measured start. Align to the approved script, which stays authoritative, handling
  punctuation, contractions and technical terms. Report mismatches, low confidence
  and interpolation.
- Group words into readable, non-overlapping 3–6-word captions (configurable, at
  most two lines) within the measured duration. Typed contracts; captions.json and
  captions.srt with full provenance under ignored data/.
- Planned caption style inside the storyboard caption safe area. CLI: plan,
  download-model, generate, show. Download is separate from offline inference. See
  [CAPTIONS.md](CAPTIONS.md).

**Phase 3.3 status: implemented.** Verification: **403 tests pass** (386 existing +
17 caption tests) with warnings treated as errors; all six environment checks pass.
The pilot caption plan passes every identity check. Both extras installed and
imported in a throwaway venv. No model was downloaded and no audio was transcribed;
the narration and storyboard were not regenerated. Rendering, publishing and
frontend remain future work.

## Phase 4.1 completion criteria

- An independent Remotion + React + TypeScript project in `renderer/` with exact
  pinned dependencies, a lockfile, all Remotion packages on one version, and Node 22.
  npm commands for Studio, type checking, tests and preview renders.
- A reusable channel design system: palette, typography, and locally vendored,
  OFL-licensed Inter. No runtime external font requests.
- A safe asset preparation operation that verifies script revision, approval,
  workflow identity, narration fingerprint and hashes, storyboard execution and
  caption integrity. It writes an ignored renderer manifest and an audio copy without
  modifying originals.
- Typed interfaces with runtime validation. A 1080 × 1920, 30 FPS, 2194-frame `Pilot`
  composition with the original narration, frame-based scene selection and
  storyboard safe areas.
- Animated Scene 01 (frames 0–97). Word-timed captions in the caption safe area.
  Labeled placeholders for scenes 02–06. A Scene 01 preview render verified with
  FFprobe. See [RENDERER.md](RENDERER.md).

**Phase 4.1 status: implemented.** Verification: **408 Python tests pass** (403
existing + 5 render-preparation tests) with warnings treated as errors. All six
environment checks pass. `npm run typecheck` is clean and **18 Vitest tests pass**.
Real pilot preparation passed every identity check and left the originals
byte-identical. Remotion Studio served the full timeline with the prepared manifest,
audio and fonts. The Scene 01 render was checked with FFprobe: h264 1080 × 1920,
30/1 fps, 98 frames, 3.267 s, AAC 48 kHz audio whose levels match the source
narration. Narration, captions and storyboard were not regenerated, and no paid
request was made. The remaining storyboard components, final scenes 02–06,
review/approval of renders, publishing and the dashboard remain future work.

## Phase 4.2 completion criteria

- A reusable, frame-driven graphics library with no new dependencies. It covers
  illustration containers, grids, axes, arrows, diagram nodes, moving markers, path
  tracing, isometric shapes, layer stacks, labels, animated text, and motion and
  easing utilities, all reusing the channel tokens, fonts and safe areas.
- A typed component registry that maps storyboard component types to React
  primitives with honest implemented/planned status. Pilot compositions, with
  explicit local geometry, are kept separate from the reusable primitives. Bindings
  render a composition only for the matching script, beat components and beat
  lengths; anything else falls back to the labeled placeholder.
- Animated Scene 02 (model → slicer → layer-organized instruction marks) and
  Scene 03 (G-code label → grid → continuous illustrative square route). Beat
  boundaries are verified against the prepared manifest. Scene 01, narration,
  captions, storyboard timing and validation are unchanged.
- Tests for motion utilities, components, beat selection and timeline boundaries.
  Stills of every new beat. A Scenes 01–03 preview render verified with FFprobe.
  See [RENDERER.md](RENDERER.md).

**Phase 4.2 status: implemented.** Verification: **408 Python tests pass** with
warnings treated as errors, and all six environment checks pass. `npm run typecheck`
is clean and **39 Vitest tests pass** (18 existing + 21 new). Scene 01 stills at
frames 5, 20, 60 and 90 are byte-identical to the Phase 4.1 renders. The
`render:scenes01-03` output was checked with FFprobe: h264 1080 × 1920, 30/1 fps,
740 frames, 24.667 s, AAC 48 kHz stereo audio whose levels match the source
narration. No paid request was made, and no production artifact was regenerated or
modified. Scenes 04–06, the three planned components, transitions, music, publishing
and the dashboard remain future work.

## Phase 4.3 completion criteria

- Implement the remaining component types, `code_snippet`, `motion_graph` and
  `labeled_mechanical_illustration`, as configurable, reusable primitives, and
  update the typed registry (all ten types now have primitives). Pilot geometry and
  scientific examples stay in scene configs.
- Animated Scene 04 (symbolic G1 template; X/Y/Z with matching axes; E and F;
  matching absolute and relative reference diagrams whose arrows are measurements,
  not travel), Scene 05 (firmware, move queue, coordinated move with both axes
  arriving together, illustrative speed-time graph showing speed as height and
  acceleration as slope, with the Marlin attribution) and Scene 06 (Klipper
  calculation, stepper positions and step timing with a generic motor, two generic
  machines, the Model → Layers → Commands → Motor motion chain). Every beat
  boundary is verified against the prepared manifest.
- No placeholders remain in the pilot. Incompatible configurations still fall back
  to the labeled placeholder with a reason.
- Tests for the new components, scene matching, beat boundaries and the key
  movement and graph properties. Stills of every new beat. A complete 2194-frame
  review MP4 rendered with `npm run render:pilot-preview` and verified with
  FFprobe. See [RENDERER.md](RENDERER.md).

**Phase 4.3 status: implemented.** Verification: **408 Python tests pass** with
warnings treated as errors, and all six environment checks pass. `npm run typecheck`
is clean and **53 Vitest tests pass** (39 existing, updated where earlier tests
assumed planned components or placeholders, + 14 new). Stills of Scenes 01–03 are
byte-identical to their Phase 4.2 renders.
`data/renderer/out/pilot-full-preview.mp4` was checked with FFprobe: H.264 (High)
1080 × 1920, 30/1 fps, 2194 frames (decoded count confirmed), 73.133 s video; AAC
48 kHz stereo audio of 73.152 s, covering the full 73.125 s narration, with levels
matching the source. No paid request was made, and no script, narration, storyboard
or caption was regenerated. Review and approval of the video, music, audio
mastering, publishing, the dashboard and autonomous composition remain future work.
The preview is not authorized for publication.

## Phase 4.4 completion criteria

- A reusable local mastering and export operation (FFmpeg/FFprobe). It applies
  two-pass loudness normalization to configurable channel targets (−16 LUFS, −2 dBTP,
  7 LU), stream-copies the video, outputs AAC stereo at 48 kHz, and leaves the review
  MP4 unchanged.
- The encoded result's loudness and true peak are measured. Video resolution, frame
  rate, frame count, duration, codecs and audio/video timing are verified.
- A production manifest records hashes, identity, settings, before/after loudness,
  verification results, AI narration disclosure and publication status.
- Background music is disabled, with a reserved soundtrack hook. Tests, a CLI and
  documentation are included. See [MASTERING.md](MASTERING.md).

**Phase 4.4 status: implemented.** Verification: **415 Python tests pass** (408 + 7)
with warnings treated as errors, and all six environment checks pass. All 53
renderer tests pass. `data/renderer/out/pilot-mastered.mp4`: −16.02 LUFS (−22.36
before), −2.46 dBTP (−2.59 before), LRA 2.7 LU, using dynamic normalization; `ebur128`
independently measured −16.0 LUFS and −2.5 dBTP. The video bitstream is identical:
H.264 1080 × 1920, 30 fps, 2194 frames, 73.133 s. The audio is AAC 48 kHz stereo,
starting at 0 and lasting 73.200 s, covering the 73.125 s narration. All 15 checks
passed, and the review MP4's hash was unchanged. No paid request was made, nothing
was regenerated, and nothing was published. The master awaits final owner review and
publication approval.

## Phase 5.1 completion criteria

The owner reports publishing the first pilot under @logicframe. Publishing happened
outside StudioFlow, which never publishes. Phase 5.1 prepares automated visual
composition without building the agent:

- An audit of the ten implemented component types against their actual primitive
  props, recorded as a versioned, machine-readable catalog. Each type lists its
  properties, types, required fields, defaults, operations, layout requirements, an
  example and its limitations. The catalog advertises nothing the primitives cannot draw.
- A typed composition schema (`studioflow.visual-composition.v1`):
  - identity, scenes and beat references;
  - positioned, layered elements with discriminated component props;
  - color roles and text styles;
  - unit-space geometry;
  - beat-fraction animation steps;
  - claim references and illustrative labels.
  It contains no frame numbers and no free-form code, CSS, URLs or assets.
- Deterministic validation with fixed rule codes:
  - geometry, frame, safe-area and caption-area checks, plus text fit;
  - layer order and animation order;
  - storyboard scene and beat coverage, script and narration identity, and claims.
- One authoritative source (Pydantic). The JSON Schema, catalog and Zod schema are
  generated from it, and tests fail on stale files, schema disagreement or rule
  disagreement.
- Six synthetic examples, including a LiDAR-inspired ray example, all labeled as test
  data. See [VISUAL_COMPOSITION.md](VISUAL_COMPOSITION.md).

**Phase 5.1 status: implemented.**
- **Python:** 428 tests pass (415 + 13) with warnings treated as errors.
- **Renderer:** 119 Vitest tests pass (53 + 66), and `npm run typecheck` is clean.
- **Pilot unchanged:** the renderer still lists the 2194-frame Pilot composition.
- **Nothing else run or changed:** no paid request was made, no production artifact
  was regenerated, and no video was rendered or published.
- **Still future work:** the Visual Composition Agent and a generic
  composition-to-primitive renderer.

## Phase 5.2 completion criteria

- **Generic renderer:** a Remotion composition that renders validated visual composition
  JSON, independent of the hand-built pilot scenes. It covers loading, validation against
  the storyboard outline, scene and beat resolution, positioning, layer order, component
  selection and frame-based animation.
- **Adapters:** one for each of the ten catalog component types, reusing the existing
  primitives. Normalized geometry is converted into each element's box, and the
  adapters respect color roles, typography, bounds and supported operations.
- **Animation:** deterministic execution of all eleven operations, timed as fractions
  of the authoritative storyboard beats, and continuous within and across beats.
- **Demos:** Studio previews of the synthetic examples, each labeled a development demo
  unsuitable for publication, with a frame-by-frame beat readout.
- **Render verification:** representative stills covering every type and operation,
  a synthetic LiDAR MP4 verified with FFprobe, and clear failure on invalid input.
- **Mismatches resolved:** any contract/implementation mismatches found are fixed in
  both validators. The pilot stays unchanged.

**Phase 5.2 status: implemented.** See
[VISUAL_COMPOSITION.md](VISUAL_COMPOSITION.md#generic-rendering-phase-52).
- **Tests:** 428 Python tests and 143 Vitest tests pass (119 + 24), `npm run typecheck`
  is clean, and the contract files are up to date.
- **Demos:** seven Studio demos, including a new `layers-and-code` example so all types
  and operations are covered.
- **LiDAR MP4:** H.264 1080 × 1920, 30 fps, 360 frames, 12.000 s, with no frame-to-frame jumps.
- **Stills:** 24 inspected stills with no caption-area intrusion, clipping or overflow.
- **Pilot:** 8 pilot stills were byte-identical before and after the one primitive change
  (an optional `LayerStack.activeAmount`).
- **Nothing else run or changed:** no paid request was made, nothing was regenerated, no
  production video was rendered, and nothing was published.
- **Still future work:** the Visual Composition Agent.

## Phase 5.3 completion criteria

- Fifth specialized worker: injected AIProvider, typed request/result, exact saved
  storyboard/script revision/narration/approval identity and provenance checks.
- Compact task data, authoritative catalog/tokens, relevant validated examples and
  strict creative-only structured output; authoritative identity/timing assembled
  deterministically, existing full Python and TypeScript validation retained.
- Seven advisory creative warning types, fixed safe validation failure codes,
  append-only execution/result artifacts, plan/demo/generate/show CLI.
- One bounded live attempt, zero retries, existing ledger and $5/$0.50 allowances;
  conservative six-scene capacity check rejects oversized live configurations.
- Actual synthetic storyboard-agent-to-composition-agent-to-renderer handoff;
  original pilot and production media unchanged. No paid generation authorized.

See [VISUAL_COMPOSITION_AGENT.md](VISUAL_COMPOSITION_AGENT.md) for implementation,
capacity estimates, commands and limitations. Scene-by-scene generation, automatic
repair, a visual quality agent and genuine LiDAR production remain future work.

**Phase 5.3 status: implemented.** All **462 Python tests** (428 + 34) pass with
warnings treated as errors; **148 renderer tests** (143 + 5) pass. TypeScript
typecheck is clean, generated contracts are current, and all six environment checks
pass with the documented Node 22 PATH. Exact saved one/six-scene agent outputs pass
both validators. A new synthetic preview was rendered: H.264 1080 × 1920, 30 FPS,
360 frames, 12.000 seconds; four representative frames were inspected. No paid
request was executed, no production media was replaced, and nothing was published.

## Phase 5.4 completion criteria

- Typed scene request/result and creative-only output using existing visual elements;
  deterministic scene identity, storyboard timing and global element namespacing.
- Sequential generation with shared compact creative context, bounded continuity
  summaries, per-scene full validation and immediate preservation of successes.
- Initial calls bounded by validated scene count; one explicit replacement attempt
  per scene maximum, shared original execution/budget UUID and unchanged $5/$0.50
  allowances. Existing content workflow keeps its three-call default. Zero retries.
- Inspectable failed/interrupted attempts, immutable scene versions and assemblies,
  failed-replacement blocking and stale-continuity warnings.
- Offline planning, complete/failing-and-replaced synthetic demos, CLI single-scene
  and complete generation, inspection, deterministic assembly and generic renderer
  compatibility. No real LiDAR generation or production pilot changes.

See [SCENE_COMPOSITION_WORKFLOW.md](SCENE_COMPOSITION_WORKFLOW.md). Full crash
recovery, background/parallel execution, live quality evaluation and actual LiDAR
production remain future work.

**Phase 5.4 status: implemented.** All **498 Python tests** (462 + 36) pass with
warnings treated as errors. All **152 renderer tests** (148 + 4) pass; TypeScript
typecheck is clean and generated contracts remain current. All six environment
checks pass with the documented Node 22 PATH. Complete and failed/replaced mock
sequences export configurations accepted by both validators. The repaired synthetic
sequence rendered as H.264 1080 × 1920, 30 FPS, 2,160 frames, 72.000 seconds, silent;
six representative frames were inspected. No paid requests, production renderer/media
changes, dependency changes, or publishing occurred.

## Phase 5.5A completion criteria

- Four supplied primary LiDAR source pages accessed, brief verbatim evidence and
  explicitly separate paraphrased notes recorded in inputs/sources/lidar.json.
- LogicFrame project `5055c238-e328-4107-9231-14505531563b` reserved; robotics category,
  general audience, pulsed time-of-flight scope, 75 seconds and 170–185-word target.
- Existing content CLI dry-run validated without printer-specific defaults, API
  clients, credentials, workspace/ledger access or reservations. SourceInput and
  WorkflowRequest checks pass; all 27 existing content-command tests pass.
- Downstream commands inspected; generic audio/caption integration, isolated static
  asset paths, pilot bindings/default filenames and finite visual capabilities
  documented with proposed minimal fixes, not implemented here.

**Phase 5.5A status: preparation complete.** See [LIDAR_PRODUCTION.md](LIDAR_PRODUCTION.md)
for exact dry/live commands, evidence and compatibility findings. Workspace
registration happens with the future owner-run content command. No application,
renderer, dependency or production-media changes; no paid requests, approvals,
narration, compositions or publishing. Real generation and rendering integration
remain subsequent work.

## Phase 5.4.1 completion — visual text fitting and existing LiDAR recovery preparation

- Inspected the real execution: Scene 01 succeeded, Scene 02 failed twice with
  text-fit codes only, and no failed output configurations were saved. Exact prior
  failing elements cannot be inferred or recovered from usage metadata.
- Safe typed diagnostics, catalog formulas/validator-tested examples and bounded
  corrective context; private schema-valid candidates retained for future failures.
- Finite local layout/style adjustment preserves wording, tokens, references and
  timing; collision/safe-area checks and full unchanged validation remain mandatory.
- One explicit text-fit-only recovery grant for one exhausted scene, tied to exact
  failed attempt IDs and the original execution/budget. Existing dollar allowances,
  zero SDK retries and normal call defaults remain unchanged. No live call executed.
- All **516 Python tests** (498 + 18), **156 renderer tests** (152 + 4), TypeScript
  checking, generated-contract checks and six environment checks pass. Original
  execution files and spending database hashes are unchanged; no recovery attempt
  or grant has been added during development.

See [TEXT_FIT_RECOVERY.md](TEXT_FIT_RECOVERY.md) for the exact owner-only Scene 02
recovery and Scenes 03–06 continuation commands. Actual recovery remains pending
the owner's explicit live invocation; upstream artifacts and the pilot are preserved.

## Phase 5.4.2 completion — validated offline scene candidate repair

- Diagnosed the live LiDAR Scene 05 failure (attempt 7 of 8):
  - `scene-05-beat-05` lacks an `animated_text` element, with 12 of 12 elements used.
  - Two text-fit issues: a heading that wraps in a 110 px box, and two 245 px node
    labels in 207 px parts.
  - The 5.4.1 pass was blocked by the mixed codes, and also by the beam overlay
    drawn in the same box.
- Added an explicit, offline `scene-repair` command (dry run / `--save` /
  `--accept`, optional `--candidate-file`). It constructs no provider and opens no
  ledger or credentials.
  - The `offline-repair-v1` layout policy reduces text failures without hiding or
    adding others, and allows centred widening under co-registered overlays.
    `text-fit-v1` is unchanged.
  - Coverage and other violations become exact requirements; nothing is invented.
- Versioned, append-only `repairs/` records hold provenance digests, change
  history, requirements and review flags. Acceptance requires the full unchanged
  validator.
- Accepted repairs complete their failed source attempt for selection, assembly
  and continuation, with no attempt, ledger row, reservation or ceiling change.
- **529 Python tests** (516 + 13) and **162 renderer tests** (156 + 6) pass, along
  with typecheck, contract checks and 6/6 environment checks. The shared
  repair-parity corpus gives identical codes in both languages.
- The real execution and the spending database are byte-identical. Scene 05 is not
  yet accepted: a human-edit proposal awaits owner review. Scene 06 can then use
  the 8th and final call. See [SCENE_REPAIR.md](SCENE_REPAIR.md).

## Phase 5.5B completion — generic production rendering and LiDAR review preview

- New generic preparation, `scripts.prepare_production`:
  - verifies composition integrity (current assembly, digests, exported files);
  - verifies project, workflow, script, revision, narration, caption and
    storyboard identities;
  - checks frame-exact timing against the storyboard as the only timing source;
  - writes isolated `prepared/productions/<project>/<production>/` assets.

  The pilot's `prepared/current` and all originals are untouched.
- New generic Remotion `Production` composition: `VisualCompositionView` + real
  narration `<Audio>` + the existing `Captions`. It is validated in
  `calculateMetadata` and has optional development guides. There is no
  LiDAR-specific code. Pilot, `Visual-composition` and the synthetic demos are
  unchanged, and 8 representative pilot stills are byte-identical.
- Rendered the LiDAR review MP4: H.264 1080 × 1920, 30 fps, 2,078 decoded frames
  (69.267 s), with AAC stereo 48 kHz audio. All nine FFprobe checks pass.
- Reviewed 60 frames (3 per beat) and 6 contact sheets. Nine visual issues are
  documented with scene, element and frame references. Two are high severity: the
  Scene 05 beam strikes through labels, and the Scene 06 point labels are
  occluded. The equation, the device qualification and the illustrative
  point-cloud labelling are correct. No unsupported factual claims were found.
  Corrections await versioned review edits and the owner's decision.
- **536 Python tests** (529 + 7), **169 renderer tests** (162 + 7), typecheck,
  contract checks, 6/6 environment checks and `git diff --check` all pass. See
  [PRODUCTION_RENDERING.md](PRODUCTION_RENDERING.md) and
  [LIDAR_REVIEW.md](LIDAR_REVIEW.md). Mastering follows owner review.
- **Audio follow-up.** The owner heard no audio. The MP4's AAC narration was
  correct: correlation 0.999 with the narration, 0 ms offset, 100 % coverage.
  The cause was VS Code's bundled FFmpeg, which has no AAC decoder.
  - `verify` now checks audio content: audible, level, content, sync,
    completeness and caption-speech alignment.
  - `prepare_production ide-copy` writes a verified copy with bit-identical
    H.264 and MP3 audio (`review-preview-v2-ide-mp3.mp4`).
  - **543 Python tests** (+7), and the 169 renderer tests are unchanged.
  - The pilot is unchanged.

## Phase 5.5C completion — versioned visual review and editing

- **Generic review-edit workflow.** The workflow is offline: no provider,
  credential or ledger. It consists of `studioflow_ai/visual/review_edit.py` and
  `scripts.review_edit` (`plan`, `accept`, `approve`, `inspect`).
  - **Edits.** Reasoned per-element `set`, `add_element` and `remove_element`
    operations on completed scenes.
  - **Dry run first.** Every edit gets a dry run with the Python and renderer
    TypeScript validators. Claim links, qualification tags, recurring-object
    elements and unchanged scenes are preserved.
  - **Revisions.** Append-only `review-revisions/` record checksums, changes,
    reasons and review flags, and are re-derived from base and edits on every
    load.
  - **Production kind.** A revision prepares as a new `review_revision`
    production, without touching historical exports.
  - **Approval.** Visual approval is a separate record that cannot authorise
    publication.
  - **Frame windows.** `prepare_production frames` renders scene, beat or
    frame windows for review.
- **LiDAR revision `4dcb0c42-…`.** It corrects review issues 1–5 and 9 (Scenes
  02, 04, 05 and 06) using existing components only.
  - The new review MP4 passes all 15 video and audio-content checks; its MP3
    IDE copy verifies.
  - Unchanged scenes are pixel-identical at 12 representative frames, and all
    157 earlier artifacts are byte-identical.
  - The pilot stills are byte-identical.
  - Issues 6–8 remain catalog v1 limitations.
- **Tests.**
  - **564 Python tests** (543 + 21) and **171 renderer tests** (169 + 2; the
    external validation hook is skipped in normal runs).
  - Typecheck, contract checks, 6/6 environment checks and `git diff --check`
    all pass.
- **Docs.** See [REVIEW_EDITING.md](REVIEW_EDITING.md) and
  [LIDAR_REVIEW.md](LIDAR_REVIEW.md#phase-55c-corrections).
- **Pending at the end of 5.5C.** Owner visual approval of the revision, then audio mastering.

## Phase 5.5D completion — generic production mastering and publication package

- **Generic mastering.** `studioflow_ai/render/production_master.py` and
  `scripts.production_package master`.
  - **Preflight.** Binds the visual result to the manifest (result,
    composition and outline checksums, id, kind). For a review revision, it
    re-derives the revision and requires a live owner visual approval. The
    review MP4 must pass all checks, including audio content.
  - **Spot check.** Remotion-still PSNR at each scene's mid frame (≥ 30 dB).
  - **Mastering.** The unchanged Phase 4.4 two-pass mastering, with the video
    stream copied.
  - **Re-verification.** Independent `ebur128` and LRA measurements, an
    audio-content check against the narration, the decoded frame count, and
    confirmation that the review MP4 is unchanged.
- **Publication package.** `studioflow_ai/render/publication.py` and
  `scripts.production_package package`.
  - **Copy validation.** The authored metadata's copy claims must map to
    approved research claims, and the AI disclosure line must appear verbatim.
    The cover frame must be caption-free.
  - **Package contents.** The master, the manifest copy, the post copy, a
    cover frame, source references, an AI disclosure checklist, a readiness
    report with 12 gates, and `production-package.json` with file checksums.
  - **Publication status.** Always `not_authorized`.
- **LiDAR revision `4dcb0c42-…`.**
  - Owner visual approval was recorded after explicit confirmation.
  - The "Wall" label and all advisory warnings were reviewed as supported.
  - Mastered to −16.0 LUFS (ebur128), −2.5 dBTP and 2.8 LU, from −22.47 LUFS,
    −3.94 dBTP and 2.9 LU. All 26 checks pass, the H.264 stream is
    bit-identical and spot-check PSNR is 37–43 dB.
  - Package: `data/publication/5055c238-…/4dcb0c42-…/`. 8 of 12 readiness
    gates remain open, and the video is **not authorised for publication**.
- **History and pilot.** All 342 pre-existing artifacts are byte-identical,
  including the pilot.
- **Tests.**
  - **570 Python tests** (564 + 6) and **171 renderer tests** (unchanged).
  - Typecheck, contract checks, 6/6 environment checks and `git diff --check`
    all pass.
- **Docs.** See [PUBLICATION_PACKAGE.md](PUBLICATION_PACKAGE.md),
  [MASTERING.md](MASTERING.md#generic-productions-phase-55d) and
  [LIDAR_REVIEW.md](LIDAR_REVIEW.md#phase-55d-mastering-and-publication-package).
- **Pending (owner).** Script publication approval, human factual review,
  storyboard and captions review, the AI disclosure checklist, the platform
  label decision, final video review and explicit publication authorisation.

## Owner-reported milestone — second LogicFrame video (LiDAR) published

- **What the owner reported.** On 2026-12-12 the owner reported that they had
  published the LiDAR video manually. StudioFlow made no upload, scheduling or
  publishing action.
- **Not recorded.** None of the following was supplied, so none is recorded:
  - the publication date and time;
  - the post URL or ID;
  - which file was uploaded (the expected file is the 5.5D
    `final-master.mp4`, SHA-256 `2dc23f1e…`, but this was not confirmed);
  - the final title, description and hashtags as posted;
  - the platform label settings;
  - a written publication-authorisation record.
- **Historical records unchanged.**
  - The 5.5D package's `production-package.json` still says
    `publication.status: not_authorized`. That is the state at packaging time,
    and the tooling never sets publication authorisation.
  - The readiness gates that were open in the package are not marked closed
    retroactively.
  - Phase 7 tooling may later record publication metadata from owner-supplied
    facts.

## Phase 5.6A completion — Remotion development skills evaluation

- **Repositories evaluated.** Three skill repositories were cloned read-only
  and inspected at pinned commits; nothing from them was executed:
  - remotion-dev/skills `95b307d6…` (Remotion License, version 4.0.549);
  - calesthio/generative-media-skills `8c85352d…` (MIT);
  - diko0071/remotion-video-skills `34dbc3b5…` (MIT, with caveats).
- **Adopted (development only).**
  - `remotion-markup`, `remotion-render` and `remotion-docs`: Markdown only,
    digest-locked in `.claude/third-party-skills.lock.json` and installed
    locally into ignored folders by `scripts.dev_skills`.
  - They are not committed, because the Remotion License does not grant
    redistribution and this repository is public.
- **Our own skill.** `.claude/skills/studioflow-remotion-development/SKILL.md`
  (committed) sets precedence, the architecture invariants, the upstream
  advice that does not apply (dependency upgrades, Google Fonts, Studio,
  `TransitionSeries` overlaps, licence checkout) and the review workflow.
- **Rejected.**
  - The router, upgrade, licence-checkout, create, Studio and Elements skills.
  - New Remotion packages.
  - Paid AI contact-sheet review.
  - Any third-party text in production-agent prompts.
  - diko0071 as a source: licence ambiguity, bun toolchain, Remotion 4.0.503,
    paid-API pipeline.
- **Deferred.** Full calesthio craft skills (practices distilled instead).
- **Audit.** The renderer is fully frame-driven and deterministic, with local
  fonts and no CSS animation.
- **Gaps identified.** Transitions, camera, time-precise collision checks,
  motion QA, a whole-film contact sheet, narration-pacing, readable-hold and
  continuity checks.
- **Phase 5.6B backlog.** B0–B10 with benefit, complexity and acceptance
  criteria; see [SKILLS_EVALUATION.md](SKILLS_EVALUATION.md#phase-56b-prioritized-backlog).
- **Tests.**
  - **578 Python tests** (570 + 8 for `dev_skills`) and **171 renderer tests**
    (unchanged).
  - Typecheck, contract checks and 6/6 environment checks pass. The installed
    skills verify against the lock.
- **Nothing published, rendered or changed.** No paid calls, no video
  generation, no changes to either published video and no new dependencies.

## Phase 5.6B.1 — stabilized visual-quality diagnostics (2026-12-15)

Commit 0305177 introduced animation-aware collision heuristics, composition-motion
checks, decoded-frame motion/flash analysis, paginated contact sheets and the
`review_diagnostics` CLI. Stabilization fixes invalid synthetic fixtures and
settled-window expectations, plus an implementation false positive where a scene
cut was reported as a caption discontinuity. All findings remain advisory.

The existing original and corrected LiDAR previews reproduce 6 and 0 actionable
findings respectively, with 40 sampled tiles each. No production was regenerated.
See [QUALITY_DIAGNOSTICS.md](QUALITY_DIAGNOSTICS.md) for verification and limitations,
and [RENDERER.md](RENDERER.md#b0-licensing-and-telemetry-review-2026-12-15) for B0.

Remaining scope: 5.6B.2 is B4/B5/B8/B9 plus B10 policy documentation;
5.6B.3 is B6/B7 (versioned transitions and camera). Neither has begun.
B1's TypeScript warning-parity acceptance criterion remains open: structural
validator parity is preserved, but these advisory diagnostics run only in Python.
B3 uses paginated sheets rather than the originally proposed single image/64 tiles.

Stabilization verification: 601 Python tests pass with warnings treated as errors;
171 renderer tests pass with the opt-in external-validation bridge skipped in the
ordinary run (exercised by Python review-edit tests). Typecheck, generated-contract
check, three pinned skill verifications, 6/6 environment checks and diff whitespace
check pass. SHA-256 confirms all 468 pre-existing data/prepared files unchanged.

Owner-machine follow-up (2026-12-15): local artifacts enable the full 601-test
Python run (`-W error`, no skips) and 171 renderer passes with only the opt-in
external bridge skipped in the ordinary renderer run; that bridge passes through
Python. All three installed skills verify. Fresh original/corrected/mastered LiDAR
reports reproduce **6 / 0 / 0** actionable findings. All 478 files present before
the follow-up retain their SHA-256 hashes; spending remains 17 settled requests
and $0.270577. Typecheck, contracts, 6/6 environment checks and diff checks pass.
See QUALITY_DIAGNOSTICS.md for exact report directories and comparison evidence.

## Phase 5.6B.2 — creative quality and scene guidance

B4 adds exact-label narration/reveal alignment, late reading windows, inactive
starts and parked-scene heuristics. B5 adds readable holds, word density, simultaneous
text blocks, competing headings, weak hierarchy, clustered text with unused vertical
space, and uncertain label proximity. B8 compares only explicitly bound objects,
with ambiguity and missing-metadata reporting. B9 uses original `scene-creative-v2`
instructions tied to checks; v1 instructions remain selectable for request
reconstruction. No historical artifacts or closed visual contracts changed.

LiDAR actual results and thresholds are in [CREATIVE_QUALITY.md](CREATIVE_QUALITY.md).
Corrected/mastered LiDAR have 27 new advisory creative findings, not zero. The six
versus zero historical collision/motion comparison is preserved. LiDAR lacks explicit
recurring-object bindings, so no cross-scene identity verdict is inferred.
B10 kit-promotion policy remains deferred; B6/B7 transitions/camera remain 5.6B.3.

Phase 5.6B.2 final verification: **615 Python tests pass with warnings as errors**
(601 baseline + 14 new). Renderer **171 pass / 1 intentional bridge skip**;
Python exercises the bridge. Typecheck, generated contracts, all three skill
verifications, 6/6 environment checks and diff checks pass. All 493 files present
before this phase retain their hashes, including the earlier 478-file baseline.
Spending remains 17 settled requests, $0.270577. No paid generation or publication.
