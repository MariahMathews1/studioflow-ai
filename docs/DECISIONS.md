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
