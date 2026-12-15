# StudioFlow AI

StudioFlow AI is a local-first workspace for producing original, faceless educational
TikTok videos about technology, science, robotics, computing, and engineering.
The target format is 1080 × 1920, 9:16, 30 FPS, approximately 65–90 seconds, with
original animated explanations, AI narration, and animated captions. A human must
review and approve each final video before publishing.

**Current status: Phase 5.6B.2 creative-quality diagnostics and scene guidance implemented.** Local,
advisory analysis covers animation-aware collisions, composition motion, decoded
video jumps/flashing and whole-production contact sheets. See
[QUALITY_DIAGNOSTICS.md](docs/QUALITY_DIAGNOSTICS.md) for commands, verification,
limitations and the original-versus-corrected LiDAR comparison (6 versus 0
actionable findings). Both LogicFrame videos were published manually by the owner.
See [CREATIVE_QUALITY.md](docs/CREATIVE_QUALITY.md) for narration pacing, readable
holds, hierarchy, explicit-object consistency and versioned scene guidance.
The corrected LiDAR now has 27 additional advisory creative findings; its earlier
zero applies to the Phase 5.6B.1 checks only. Phase 5.6B.3 (transitions/camera) remains
unimplemented; do not begin it in this milestone.
Pinned development skills remain local-only; see [SKILLS_EVALUATION.md](docs/SKILLS_EVALUATION.md).

The phase summaries below record historical milestones and their gates at the time.
Later milestones supersede earlier pending-work statements.

Phase 5.5D generic production mastering and publication
package. Any prepared production can be mastered after binding,
visual-approval, audio-content and rendered-still checks. Its owner-facing
publication package records provenance, verification, post copy, sources, an AI
disclosure checklist and readiness gates; see
[PUBLICATION_PACKAGE.md](docs/PUBLICATION_PACKAGE.md). The LiDAR video is
visually approved and mastered (−16.0 LUFS, −2.5 dBTP) but **not authorised for
publication**: owner reviews remain open.

Phase 5.5C versioned visual review editing: completed compositions can be
corrected offline with reasoned, validated, append-only review revisions; see
[REVIEW_EDITING.md](docs/REVIEW_EDITING.md).

Phase 5.5B generic production rendering: a
generic `Production` Remotion composition renders any prepared project. It combines
validated AI-generated visuals with real narration and word-timed captions; see
[PRODUCTION_RENDERING.md](docs/PRODUCTION_RENDERING.md). The first LiDAR review
preview (1080 × 1920, 30 fps, 2,078 frames, AAC stereo) and its visual and factual
review are in [LIDAR_REVIEW.md](docs/LIDAR_REVIEW.md). It is unmastered and not
authorised for publication.

Phase 5.4.2 validated offline scene repair: an
explicit `scene-repair` command completes a saved failed scene candidate offline.
It applies only wording-preserving layout fixes, reports uncovered storyboard beats
as exact requirements, and accepts an explicit human edit only after full
validation, with no provider call. See [SCENE_REPAIR.md](docs/SCENE_REPAIR.md) for the
live LiDAR Scene 05 diagnosis, dry-run report and Scene 06 continuation.

Phase 5.4.1 text-fit reliability: safe diagnostics,
compact catalog guidance and a finite wording-preserving layout pass improve visual
generation. [TEXT_FIT_RECOVERY.md](docs/TEXT_FIT_RECOVERY.md) documents the existing
LiDAR Scene 02 failure and one opt-in recovery attempt under its original budget.
No paid recovery call has been made and the existing execution/artifacts are preserved.

Phase 5.5A prepared real LiDAR source input,
editorial configuration, a reserved project UUID and verified nonbillable content
commands in [LIDAR_PRODUCTION.md](docs/LIDAR_PRODUCTION.md). The owner subsequently
ran the upstream production stages and began visual generation; see the recovery
record above for the current state. That runbook also records the generic
renderer's outstanding narration/caption and isolated asset-path integration gaps.

Phase 5.4 implements sequential scene generation, saved partial
results, deliberate scene replacement and versioned assembly connect the fifth worker
to the generic renderer. See [SCENE_COMPOSITION_WORKFLOW.md](docs/SCENE_COMPOSITION_WORKFLOW.md).
The six-scene synthetic plan fits with a 4,096-token bound per scene; all calls share
one $0.50 operation allowance and the unchanged $5 monthly ledger limit. Live
generation remains explicitly opt-in; no real LiDAR video has been generated.

Phase 5.3 introduced the fifth worker, VisualCompositionAgent, which
connects saved storyboards to the existing generic renderer through validated JSON.
See [VISUAL_COMPOSITION_AGENT.md](docs/VISUAL_COMPOSITION_AGENT.md) for offline
plan/demo/show commands, one-attempt live safeguards and the six-scene capacity
limitation. The published pilot is unchanged; new previews remain synthetic.

Earlier foundation: Phases 1 and 2.1–2.9 introduced typed contracts, mock providers,
three specialized workers, ContentWorkflow, an opt-in OpenAI Responses adapter,
spending safeguards, and a persistent SQLite project workspace exist. The owner
successfully verified the live connection after Phase 2.7. Phase 2.9 adds manually
verified real source input and a reusable dry-run-by-default production command.
Development/testing make no billable requests; the first genuine production script
was generated separately by the owner. Local narration, storyboards, captions,
pilot rendering/mastering and generic visual rendering followed in Phases 3–5.2.
Checkpoint recovery, dashboard, and publishing automation remain future work. The first pilot is
**“How does a 3D printer know where to move?”**

## Local setup

Run these commands from the repository root. **Pydantic v2** validates typed JSON
handoffs; the **official OpenAI SDK** supports the separately opt-in live adapter.
No credentials or paid calls are needed for setup, tests, or offline demos. Install the versions
recorded in `uv.lock` using the existing `uv` tool.

Prerequisites:

| Tool | Requirement | Initial verified installation |
| --- | --- | --- |
| Python | 3.12.x | 3.12.16 |
| Node.js | 22.x | 22.24.0 |
| npm | 10 or newer | 10.9.9 |
| Git | Available on PATH | 2.39.2 |
| FFmpeg / FFprobe | Available on PATH | 9.1 / 9.1 |

Python 3.12 patch releases are accepted; the project does not require exactly
3.12.13. Node and media tools are checked now for future rendering work; the
foundation does not install a JavaScript project. `.python-version` and `.nvmrc`
record the intended Python minor version and Node major version.

On this Apple Silicon Mac, Homebrew's Node 22 exists at
`/opt/homebrew/opt/node@22/bin`, while an older nvm Node 16 appears first on PATH.
Select the existing tools for this shell:

```sh
export PATH="/opt/homebrew/opt/node@22/bin:/opt/homebrew/bin:$PATH"
python3.12 -m venv .venv
source .venv/bin/activate
uv sync --locked
python --version
node --version
npm --version
```

The PATH change affects only this shell. If you already manage Node 22 through
nvm, `nvm use` can select an installed version matching `.nvmrc` instead. Do not
use the nvm command unless that version is installed. No global installations or
shell profile changes are required on this machine.

For an existing checkout with `.venv` already created, select the PATH above,
run `source .venv/bin/activate`, then `uv sync --locked`. Virtual environments are
machine-specific; recreate yours after moving the project or replacing its base
interpreter.

Verify and run the tests:

```sh
python scripts/verify_environment.py
python -m unittest discover -s tests -v
```

The verifier checks the running Python interpreter and resolves the other tools
from PATH. It prints versions and executable paths, exits `0` if all six checks
pass, and exits `1` otherwise. Version commands time out after ten seconds each.
The Phase 1 smoke test runs the real verifier and imports the local application
package; additional foundation tests cover missing tools, old Node versions, and
timeouts. Phase 2.1 tests cover the nine contracts, references, duration rules,
review statuses, JSON round trips, and revision-specific approval records.
Phase 2.2 tests cover provider envelopes, deterministic mocks, simulated usage and
failures, structured parsing, and execution with network entry points blocked.
Phase 2.3 adds input validation, request/prompt construction, source grounding,
safe failures, simulation labels, contract compatibility, and offline demo tests.
Phase 2.4 adds scriptwriting, research handoffs, claim/revision validation, narration
estimates, and preservation of upstream provenance through downstream generation.
Phase 2.5 adds evidence-limited factual review, narration findings for uncited
assertions, explicit coverage, deterministic outcomes, and a three-worker demo.
Phase 2.6 adds deterministic orchestration, safe partial failures, stage/events,
monotonic timing, and separate actual/simulated/unknown usage aggregation.
Phase 2.7 adds fake-client/HTTP-transport SDK tests, request mapping, strict schema
projection, safe SDK errors, persistent Decimal budgets, and smoke-test opt-in.
Phase 2.8 adds project/run persistence, validated reconstruction, transactional
failure tests, explicit spending associations, exports, and offline workspace CLI.
Phase 2.9 adds real-source bundle validation, production command safeguards, and
fake-client tests for the complete persistent handoff and review/cost reporting.

Run the synthetic research demonstration without network access or credentials:

```sh
.venv/bin/python -m scripts.demo_research
```

It prints a JSON research result labeled simulated and not fact-checked. The mock
returns canned content; it does not conduct real research. See
[RESEARCH_AGENT.md](docs/RESEARCH_AGENT.md) for the interface and evidence rules.

Run the full synthetic research-to-script handoff:

```sh
.venv/bin/python -m scripts.demo_scriptwriting
```

It passes the actual ResearchAgent result to ScriptwritingAgent and prints the
topic, script segments, claim IDs, timing, provider metadata, provenance, and
unreviewed status. All demonstrated content is synthetic and unsuitable for
publication. See [SCRIPTWRITING_AGENT.md](docs/SCRIPTWRITING_AGENT.md).

Run the complete three-worker handoff with positive and revision-required cases:

```sh
.venv/bin/python -m scripts.demo_factchecking
```

It consumes actual upstream worker outputs and returns a research/narration report,
coverage, and editorial outcome. All content and review verdicts are synthetic.
Even a complete review with no blockers is unsuitable for real publication; it is
not independent verification or human approval. See
[FACT_CHECKING_AGENT.md](docs/FACT_CHECKING_AGENT.md).

Run the orchestrated workflow demonstration:

```sh
.venv/bin/python -m scripts.demo_workflow
.venv/bin/python -m scripts.demo_workflow --json
```

It uses ContentWorkflow with separate mock providers and shows awaiting human
review, revision required, incomplete review, and scriptwriting failure preserving
research. --json includes complete artifacts, execution records, events, usage,
and provenance. All examples are synthetic and unpublishable. See
[WORKFLOW_ORCHESTRATION.md](docs/WORKFLOW_ORCHESTRATION.md).

Run the isolated persistence demonstration:

```sh
.venv/bin/python -m scripts.demo_persistence
```

It saves success and partial failure through the real ContentWorkflow, closes and
reopens its SQLite connection, validates loaded artifacts, and exports JSON copies.
Each run gets a fresh directory under data/demos/persistence, separate from real
workspace and spending history. All demonstrated content is synthetic/unpublishable.

Prepare metadata for the future pilot without generating content or spending:

```sh
.venv/bin/python -m scripts.workspace create-project --project-id a1000000-0000-4000-8000-000000000001 --topic "How does a 3D printer know where to move?" --category engineering
.venv/bin/python -m scripts.workspace projects
.venv/bin/python -m scripts.workspace project a1000000-0000-4000-8000-000000000001
.venv/bin/python -m scripts.workspace runs a1000000-0000-4000-8000-000000000001
```

The default workspace is data/workspace.sqlite3; spending stays in the separate
data/spending.sqlite3. Use --database PATH before a subcommand for another workspace.
The CLI also supports latest, run [--full], and export using saved UUIDs. See
[PERSISTENCE.md](docs/PERSISTENCE.md) for exact interfaces, spending mapping,
duplicate rules, and recovery from storage errors without rerunning agents.

Prepare the first real script workflow without calling the API or writing storage:

```sh
.venv/bin/python -m scripts.run_content --sources inputs/sources/printer_fdm_fff.json --project-id a1000000-0000-4000-8000-000000000001 --dry-run
```

The real input contains brief quotations checked against Prusa, Marlin, and Klipper
documentation on 2026-12-12, with paraphrased notes labeled separately. The plan
targets the engineering printer pilot at 75 seconds and 150 WPM, with 170–185 words
as editorial guidance. It does not generate predetermined narration.

Only after reviewing the plan, configuring credentials securely, and approving
the possible expense, the owner can execute:

```sh
.venv/bin/python -m scripts.run_content --sources inputs/sources/printer_fdm_fff.json --project-id a1000000-0000-4000-8000-000000000001 --provider openai --model gpt-6.1-terra --live --export
```

This uses the existing persistent service and shared spending ledger ($5/month,
$0.50/workflow, three calls, zero retries). It saves partial failures and exports
only completed artifacts under data/exports. The report includes stages, narration
inspection paths, findings, duration warnings, token usage, and local ledger amounts.
No live production command was run during development. See
[CONTENT_PRODUCTION.md](docs/CONTENT_PRODUCTION.md) for options and limitations.

`uv sync --locked` installs the locked dependencies into `.venv`; the first sync
needs access to PyPI unless those packages are cached. To keep uv's cache inside
the repository in a restricted environment, use
`uv --cache-dir .cache/uv sync --locked`. The cache is ignored by Git. Change
dependencies with `uv add` or `uv remove` and review both pyproject.toml and
uv.lock. Do not edit the lockfile by hand.

No `npm install` or application package build step is needed. Run commands from
the repository root so Python can find the local application and scripts. The
flat package layout remains sufficient; packaging can be added when needed.

The OpenAI smoke command defaults to a dry-run with no key access or network:

```sh
.venv/bin/python -m scripts.smoke_openai
```

See [OPENAI_PROVIDER.md](docs/OPENAI_PROVIDER.md) for private API-key entry,
verified model/pricing, $5 monthly / $0.50 workflow / 3-call local safeguards, and
the explicitly billable `--provider openai --live` command. Run that command only
after approving the expense. Local reservations are not vendor billing caps.
`.env.example` documents supported smoke settings; `.env` is not loaded automatically.

## Repository map

```text
studioflow-ai/
├── AGENTS.md                   Shared coding assistant instructions
├── CLAUDE.md                   Claude Code entry point for those instructions
├── README.md                   Setup, verification, and project orientation
├── .env.example                Credential placeholder and local budget settings
├── .gitignore                  Secrets, environments, state, and media exclusions
├── .nvmrc                      Node major version selection
├── .python-version             Python minor version selection
├── pyproject.toml              Application metadata and direct dependencies
├── uv.lock                     Exact dependency versions and artifact hashes
├── studioflow_ai/
│   ├── __init__.py             Application package
│   ├── models.py               Editorial contracts, including narration review
│   ├── production.py           SourceInput loading, editorial preparation, reporting
│   ├── agents/                 Three workers, requests/results, and prompts
│   ├── workflows/              In-memory orchestration, states, events, usage
│   ├── storage/                SQLite projects/runs, persistence service, and export
│   ├── providers/              Mock/OpenAI adapters, contracts, parsing, spending ledger
│   ├── render/                 Renderer asset preparation (4.1) and mastering (4.4)
│   └── visual/                 Composition contracts, catalog, validation, Zod generator
├── contracts/visual/           Generated catalog and JSON Schemas; synthetic examples and
│                               shared invalid-case fixtures
├── renderer/                   Independent Remotion + React + TypeScript project
│   ├── package.json            Pinned dependencies and npm commands (lockfile alongside)
│   ├── src/                    Composition, captions, design system, manifest schema;
│   │                           motion/ utilities, graphics/ primitives, storyboard/ registry,
│   │                           scenes/pilot/ compositions and geometry; composition/
│   │                           generated Zod schema, validator, generic renderer and adapters
│   ├── tests/                  Vitest manifest, timeline, motion, registry, and scene tests
│   └── public/fonts/           Vendored Inter woff2 files and OFL license
├── scripts/
│   ├── demo_research.py        Offline synthetic research demonstration
│   ├── demo_scriptwriting.py   Sequential research-to-script demonstration
│   ├── demo_factchecking.py    Complete and revision-required three-worker demos
│   ├── demo_workflow.py        Four orchestrated scenarios; summaries or JSON
│   ├── demo_persistence.py     Isolated save/reopen/export success and partial failure
│   ├── workspace.py            Project registration, saved-run inspection, export CLI
│   ├── run_content.py          Dry-run default; explicitly opt-in real content workflow
│   ├── prepare_render.py       Verify production files and prepare renderer assets
│   ├── master_video.py         Two-pass loudness mastering and verified export
│   ├── export_visual_contracts.py  Regenerate (or --check) visual contract files
│   ├── smoke_openai.py         Dry-run default; explicitly opt-in live connection test
│   └── verify_environment.py   Read-only prerequisite checks
├── tests/
│   ├── test_foundation.py      Phase 1 smoke and verifier tests
│   ├── test_models.py          Contract validation and JSON round-trip tests
│   ├── test_providers.py       Offline providers and structured response tests
│   ├── test_research_agent.py  Research inputs, grounding, safety, and offline demo
│   ├── test_scriptwriting_agent.py  Scriptwriting, handoff, timing, and provenance
│   ├── test_factchecking_agent.py   Evidence review, coverage, policy, and offline demo
│   ├── test_workflow.py            Orchestration, partial failures, events, and usage
│   ├── test_openai_provider.py     Fake API/SDK mapping, safety, smoke, workflow tests
│   ├── test_spending.py            Decimal accounting, limits, and restart persistence
│   ├── test_persistence.py         Workspace, transactions, service, export, and CLI
│   ├── test_run_content.py         Source loading, dry-run guards, fake live execution
│   ├── test_render_prepare.py      Renderer preparation identity and read-only checks
│   ├── test_render_master.py       Loudness parsing, settings, end-to-end mastering
│   ├── test_visual_contracts.py    Catalog, schema, validation, examples, parity
│   └── fixtures/
│       ├── synthetic_pilot.json  Fictional printer pilot data; not verified research
│       ├── synthetic_scriptwriting.json  Fictional narration; not publishable
│       └── synthetic_factchecking.json   Canned fictional review verdicts
├── data/
│   └── .gitkeep                Local working data placeholder; contents ignored
├── inputs/sources/
│   └── printer_fdm_fff.json    Real manually verified primary-source input (not a fixture)
└── docs/
    ├── PROJECT_CHARTER.md      Business goals, audience, budget, and scope
    ├── ARCHITECTURE.md         Planned components, boundaries, and agent roles
    ├── ROADMAP.md              Phase milestones and completion criteria
    ├── DECISIONS.md            Architectural decisions and rationale
    ├── DATA_CONTRACTS.md       Model relationships, validation, and handoff examples
    ├── AI_PROVIDERS.md         Offline provider interface, mocks, and examples
    ├── RESEARCH_AGENT.md       Supplied-evidence worker and offline demonstration
    ├── SCRIPTWRITING_AGENT.md  Scriptwriting, handoffs, and narration timing
    ├── FACT_CHECKING_AGENT.md  Claim/narration review, coverage, and outcomes
    ├── WORKFLOW_ORCHESTRATION.md  Workflow state, failure handling, events, and usage
    ├── OPENAI_PROVIDER.md      SDK adapter, secure setup, pricing, budgets, smoke command
    ├── PERSISTENCE.md          Workspace schema, repository, spending mapping, CLI, exports
    ├── CONTENT_PRODUCTION.md   Real source format, production command, review/cost report
    ├── RENDERER.md             Remotion renderer setup, preparation, commands, licenses
    ├── MASTERING.md            Loudness mastering, verification, production manifest
    ├── VISUAL_COMPOSITION.md   Component catalog, composition schema, validation rules
    └── CONTENT_GUIDELINES.md   Editorial, media, and human review standards
```

## Development boundaries

Start with [AGENTS.md](AGENTS.md), then the [project charter](docs/PROJECT_CHARTER.md)
and [architecture](docs/ARCHITECTURE.md). Use the [roadmap](docs/ROADMAP.md) to keep
work within the current phase. Record consequential choices in
[DECISIONS.md](docs/DECISIONS.md), and evaluate future scripts and videos against
[CONTENT_GUIDELINES.md](docs/CONTENT_GUIDELINES.md).

For Phase 2.1, read [DATA_CONTRACTS.md](docs/DATA_CONTRACTS.md). Models describe
data shapes and relationships; they do not create a database, run agents, verify
facts, or authorize publication. The committed printer fixture is explicitly
synthetic, including its fictional review findings and approval record.

For Phase 2.2, read [AI_PROVIDERS.md](docs/AI_PROVIDERS.md). Future consumers can
receive an `AIProvider` through dependency injection; `MockAIProvider` currently
returns queued synthetic responses entirely offline. Pydantic parsing checks
response structure, not factual accuracy.

For Phase 2.3, [RESEARCH_AGENT.md](docs/RESEARCH_AGENT.md) explains the first
specialized worker. ResearchAgent receives an AIProvider, uses supplied excerpts,
and rejects invented or altered source records. A valid source reference does not
prove substantive support. Results remain explicitly not fact-checked.

For Phase 2.4, [SCRIPTWRITING_AGENT.md](docs/SCRIPTWRITING_AGENT.md) explains how
the second worker consumes the full ResearchResult, cites claims, and reports
draft timing. Simulation/synthetic labels survive the handoff even if the script
provider is not simulated.

For Phase 2.5, [FACT_CHECKING_AGENT.md](docs/FACT_CHECKING_AGENT.md) explains
the third worker. It separates research support from narration fidelity and checks
declared coverage against the exact script revision. The combined result, not the
inner research report status alone, determines whether revision or more review
is needed. No retrieval integration or approval workflow exists.

For Phase 2.6, [WORKFLOW_ORCHESTRATION.md](docs/WORKFLOW_ORCHESTRATION.md) explains
the single pipeline entry point. Results retain completed work after a failure
and expose the next action. A complete nonblocking review ends at awaiting human
review; duration warnings and publication authorization remain separate concerns.

For Phase 2.7, [OPENAI_PROVIDER.md](docs/OPENAI_PROVIDER.md) explains the optional
live adapter and spending-only SQLite ledger. Existing workers/workflow retain
their interfaces. Real research, live quality evaluation, and paid execution
remain separate owner actions; synthetic fixtures must never become real sources.

For Phase 2.8, [PERSISTENCE.md](docs/PERSISTENCE.md) explains terminal workflow
snapshots, safe partial-result storage, and explicit budget associations. Saved
snapshots preserve existing artifact IDs, revisions, provenance, and unapproved
status. Persistence and export do not establish factual accuracy or release readiness.

For Phase 2.9, [CONTENT_PRODUCTION.md](docs/CONTENT_PRODUCTION.md) explains the first
real supplied-evidence command. Dry-run does not generate content. Explicit live
selection is a spending decision, not human approval of the resulting script.

For Phase 3.1, [NARRATION.md](docs/NARRATION.md) explains local Kokoro-82M narration:
`uv sync --locked --extra narration` installs the optional speech dependencies,
`python -m scripts.narration download-model` fetches open weights once, and
`plan`/`approve`/`sample`/`generate` then run offline. Narration requires recorded
owner approval of the exact saved script revision; approval never authorizes
publication. Outputs and approvals stay under ignored `data/`.

For Phase 3.2, [STORYBOARD_AGENT.md](docs/STORYBOARD_AGENT.md) explains the
StoryboardAgent. `python -m scripts.storyboard plan` verifies the approved script and
narration identity and prints frame-exact scene windows offline. `demo` runs the mock
provider, and `generate --provider openai --live` makes one bounded, ledger-reserved
request. Storyboards are unreviewed plans.

For Phase 3.3, [CAPTIONS.md](docs/CAPTIONS.md) explains local synchronized captions:
`uv sync --locked --extra narration --extra captions`, a one-time
`python -m scripts.captions download-model`, then offline `plan`/`generate`/`show`.
Captions use the approved script text with Whisper word timing and are exported as
captions.json and captions.srt under ignored `data/`.

For Phase 4.1, [RENDERER.md](docs/RENDERER.md) explains the Remotion renderer.
`python -m scripts.prepare_render ...` verifies and copies the saved production files
into ignored `renderer/public/prepared/current/`. Then, in `renderer/` with Node 22,
run `npm ci`, `npm run studio`, `npm run typecheck`, `npm test` and
`npm run render:scene01`. Phase 4.2 adds a reusable graphics library, a storyboard
component registry and animated Scenes 02–03. `npm run render:scenes01-03` renders
frames 0–739 to `data/renderer/out/pilot-scenes-01-03-preview.mp4`. Phase 4.3 completes
the component library and Scenes 04–06. `npm run render:pilot-preview` renders the
complete 2194-frame pilot to `data/renderer/out/pilot-full-preview.mp4`, a review
preview that is not authorized for publication.

For Phase 4.4, [MASTERING.md](docs/MASTERING.md) explains final mastering.
`python -m scripts.master_video` normalizes the review audio in two passes (house
targets: −16 LUFS, −2 dBTP, 7 LU) and copies the video unchanged. It writes
`data/renderer/out/pilot-mastered.mp4` plus a verified production manifest. The master
stays pending owner review and publication approval.

For Phase 5.1, [VISUAL_COMPOSITION.md](docs/VISUAL_COMPOSITION.md) explains the visual
composition contracts. These are the typed, validated configuration the Phase 5.3
VisualCompositionAgent produces from the ten component types, with no topic-specific
React code. `python -m scripts.export_visual_contracts` regenerates the committed
catalog, the JSON Schema and the renderer's Zod schema from the Pydantic models;
`--check` verifies that they are current. Phase 5.2 adds the generic renderer, which
draws any validated composition through one adapter per component type and reuses the
graphics primitives. In Studio (`npm run studio`), the **Synthetic-demos** folder previews
the seven synthetic examples, each labeled unsuitable for publication.
`npm run render:demo-lidar` renders the synthetic LiDAR demo. The pilot keeps its
hand-built scenes.

Phase 5.3 connects saved storyboards to that renderer. Start offline:

```sh
.venv/bin/python -m scripts.visual_composition plan --example lidar-synthetic
.venv/bin/python -m scripts.visual_composition plan --example lidar-synthetic --scenes 6
.venv/bin/python -m scripts.visual_composition demo
```

Demo prints its saved result and `renderer-input.json` paths. Use `show --file
<result.json>` to inspect it, and the `Visual-composition` Remotion entry with
`--props=<renderer-input.json>` to render it. All mock previews remain synthetic.
See [VISUAL_COMPOSITION_AGENT.md](docs/VISUAL_COMPOSITION_AGENT.md) for exact commands,
safe live opt-in and the blocked six-scene capacity probe. No live call is needed.

Phase 5.4 supports the bounded scene-based alternative:

```sh
.venv/bin/python -m scripts.visual_composition scene-plan --example lidar-synthetic
.venv/bin/python -m scripts.visual_composition scene-demo
.venv/bin/python -m scripts.visual_composition scene-demo --failure-middle
```

Demo prints its execution directory and renderer props path. Use `scene-show`,
`scene-generate --scene-id ... --regenerate`, and `scene-assemble` with
`--execution-dir` to inspect, deliberately replace and version completed scenes.
Generation without `--live` or the explicit synthetic `--mock` flag is dry-run.
See [SCENE_COMPOSITION_WORKFLOW.md](docs/SCENE_COMPOSITION_WORKFLOW.md) for exact
commands, shared budgets and limitations. Existing Phase 5.3 commands are preserved.

Monthly operating spend must remain **strictly below $50 USD**. Prefer local
processing and open-source tools. Reasoning agents may propose content and plans;
ordinary software should validate data, manage files and workflow state, render
media, and account for costs. Human approval is required before publication.

Keep local databases, handoff JSON, downloaded assets, and all generated outputs
under `data/`. Store small, deliberately reviewed test fixtures alongside tests
when needed in a later phase. Git ignore rules reduce accidental commits but are
not a security boundary: review staged changes before committing.
