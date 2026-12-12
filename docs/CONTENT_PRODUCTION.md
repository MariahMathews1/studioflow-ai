# First real content command — Phase 2.9

Phase 5.5A prepares the second topic using this same command, without application
changes: [LIDAR_PRODUCTION.md](LIDAR_PRODUCTION.md). The real
`inputs/sources/lidar.json` contains four manually accessed primary sources;
explicit `--topic`, `--category robotics`, `--project-id` and `--editorial-angle`
avoid the original pilot's defaults. The actual guarded dry-run passes, and all 27
existing content-command tests pass. No live call or real LiDAR content generation
was performed. The runbook separates usable upstream commands from the remaining
generic renderer audio/caption and asset-path integration gaps.

scripts.run_content prepares a reusable supplied-evidence workflow. It uses the
existing ResearchAgent, ScriptwritingAgent, FactCheckingAgent, OpenAIProvider,
ContentWorkflow, PersistentWorkflowService, repository, export service, and ledger.
There is no second orchestrator or accounting implementation. Development and
tests make no billable requests and do not inspect credentials. Genuine production
content has not been generated during implementation; the owner runs it separately.

## Prepared primary sources

The checked-in **inputs/sources/printer_fdm_fff.json** contains four real Source
records. All four original documentation pages were accessible and inspected on
**2026-12-12**. Publication dates were not established and remain null. Source
availability and excerpt transcription were checked; this is not independent
verification of a generated script or physical printer testing.

| Source | Selected evidence location |
| --- | --- |
| [Prusa Research — PrusaSlicer General info](https://help.prusa3d.com/article/prusaslicer-general-info_1910) | Opening paragraph: model conversion to layer instructions. |
| [Marlin — G0/G1 Linear Move](https://marlinfw.org/docs/gcode/G000-G001) | Description: queued moves, coordinated coordinates, acceleration and feed rate. |
| [Klipper — G-Codes](https://www.klipper3d.org/G-Codes.html) | Standard command list: motion, origin, coordinate and extrusion modes. |
| [Klipper — Kinematics](https://www.klipper3d.org/Kinematics.html) | Generating steps: stepper calculations and printer-specific conversion. |

Source.excerpts contains only brief verbatim passages, sometimes separate fragments
from the identified section. Code-formatting markup is omitted from quoted rendered
text. Source.notes explicitly labels verification/location information, paraphrased
notes, and qualifications. Notes are not quotations or additional evidence. The
existing workers still require excerpt evidence and treat all supplied content as
untrusted data. They do not retrieve URLs. Limited excerpts can be insufficient for
a proposed assertion: preserve uncertainty or revision findings rather than inventing
support. See [CONTENT_GUIDELINES.md](CONTENT_GUIDELINES.md).

## Reusable source input

SourceInput in studioflow_ai/production.py composes existing Source records:

- schema_version: existing contract version 1.0.
- input_is_synthetic: **required strict boolean**, not inferred from a filename.
- excerpt_kind: required literal **verbatim_quotations**.
- sources: nonempty collection of existing Source objects; distinct UUIDs and
  nonempty excerpts are required for every supplied record.

The Source contract retains title, URL, publisher, optional publication date,
retrieval date, excerpts, and notes. Reuse the real pilot file's structure for new
topics, supplying actual evidence and honest verification notes. No verified status
is inferred from valid JSON or a URL. User-supplied evidence must be identified as
such; never claim original-site retrieval that did not occur. Future unavailable
sources must not receive fabricated excerpts. The loader performs no network I/O.

Real source inputs live under inputs/sources, separate from tests/fixtures. The old
synthetic VideoProject fixture is not a valid source-bundle format. Known synthetic
inputs must be labeled true; dry-run preserves that warning and live production
rejects them. Software cannot detect every dishonest provenance label or establish
that a quotation is genuine merely by parsing it. Manual source review remains
required. Do not put credentials or private tokens in source files.

## Command interface

Run from the repository root with the existing virtual environment:

```sh
.venv/bin/python -m scripts.run_content --sources inputs/sources/printer_fdm_fff.json --dry-run
```

The default is also a dry-run if --dry-run is omitted. --provider openai without
--live remains nonbillable. Dry-run validates the source bundle, WorkflowRequest,
model configuration, and distinct workspace/ledger paths, then prints the topic,
sources, audience, duration, editorial preferences, model, caps, budgets, and stages.
It creates no SDK client, reads no key, and creates no database, reservation, project,
or export. Its generated project UUID is provisional unless --project-id was supplied.

| Argument | Default / purpose |
| --- | --- |
| --sources PATH | Required SourceInput JSON file. |
| --topic TEXT | How does a 3D printer know where to move? |
| --category | engineering; existing technology/science/computing/robotics categories also supported. |
| --audience TEXT | Curious viewers without specialist knowledge. |
| --duration SECONDS | 75; existing 65–90-second validation applies. |
| --editorial-angle TEXT | Optional additional nonblank preference. |
| --project-id UUID | Optional existing/stable project; otherwise a new UUID. |
| --workspace PATH | data/workspace.sqlite3. |
| --ledger PATH | data/spending.sqlite3; retain the existing ledger across runs. |
| --provider openai | Must be explicitly supplied together with --live for generation. |
| --model NAME | gpt-6.1-terra; unknown pricing/capability configurations are rejected. |
| --live / --dry-run | Mutually exclusive; absence means dry-run. |
| --export / --no-export | Export available saved artifacts by default; never write in dry-run. |

For the pilot, source-backed preferences request an engaging original animated
educational TikTok explanation scoped to common filament-based FDM/FFF printers.
The scriptwriter receives the opening-question, slicing/G-code/coordinate/firmware/
motor-control, square/route analogy, natural terminology, qualified hardware claims,
and memorable-takeaway preferences through its existing editorial_angle field.
Research focus supplies the scope/evidence questions. Persistent system prompts
and task data remain separate. No predetermined narration or canned provider output
is included in production code.

At 75 seconds, pacing guidance is approximately **170–185 words at 150 WPM**, leaving
room for pauses. For other durations, the planning range adjusts. These are prompt
preferences, not a silent truncation/rewrite rule. Existing word-count estimates,
segment estimates, and duration warnings remain authoritative draft diagnostics;
future measured narration and actual rendered timing remain separate.

## Owner-run live execution

The owner's previous successful smoke test established connection/authentication
for that bounded test, not production quality. Credentials must already be securely
available to the provider through OPENAI_API_KEY; see [OPENAI_PROVIDER.md](OPENAI_PROVIDER.md).
The new command does not load .env, inspect a key, or accept a credential argument.
Only the existing provider accesses the key when the owner explicitly executes live.

After reviewing input and approving the possible expense, the owner can run:

```sh
.venv/bin/python -m scripts.run_content --sources inputs/sources/printer_fdm_fff.json --project-id a1000000-0000-4000-8000-000000000001 --provider openai --model gpt-6.1-terra --live --export
```

This reuses the project ID from README's metadata-only pilot example. Project
topic/category must match existing registration. Each invocation starts a new
workflow and script ID/revision 1; it does not resume or automatically revise a
previous draft. New topics should use new projects and relevant source bundles.
No live command was executed during Phase 2.9 implementation.

## Spending and response bounds

All three OpenAIProvider instances use one ledger object and the single budget UUID
assigned by PersistentWorkflowService. The existing saved spending association links
that ID to the content workflow. Defaults are fixed for this production entry point:
**$5 monthly, $0.50 workflow allowance, three attempts, zero automatic retries**.
The smoke command's optional budget environment overrides do not change these
production limits. No parallel billing table or second cost calculation is introduced.

Each stage has an **8,192-token maximum output**, including any reasoning tokens.
The existing adapter defaults to reasoning effort none, disables tools/web search,
background/storage/caching, and uses the standard tier and verified pricing record.
The larger bound accommodates structured source copying, segment IDs, and review
findings; it is a maximum, not the number charged or a promised complete response.

Downstream prompts contain actual upstream outputs. Their exact sizes and costs
cannot be calculated before those outputs exist. The existing adapter estimates
and reserves each complete request immediately before calling, checks its input
estimate limit, and settles known usage afterward. A large research artifact can
cause a later input-limit/budget rejection; earlier artifacts remain saved. Local
estimates and reservations are not guaranteed vendor-side billing limits.

The terminal report sums **existing ledger record amounts for this budget ID only**.
accounted_usd includes unresolved reservations; known_usage_cost_usd includes known
settled usage amounts only and is null when none are available. Unknown usage and
reservation counts remain explicit. No missing usage is turned into a free charge,
and earlier smoke/workflow history is neither included in this run's total nor reset.

## Saved output, inspection, and errors

The formatted JSON terminal report includes project/workflow/script IDs, final
status, stages/providers/models, research claim count, narration word count and
estimated duration, review outcome, blockers/corrections, duration warnings, token
usage, spending reference/amounts, approval flags, and artifact paths. It supplies
an exact workspace inspection command; with exports enabled, narration_path points
to script.json's ordered script.segments[].narration_text.

Complete artifacts are exported using the existing service to:

```text
data/exports/<project UUID>/<workflow UUID>/
    research.json
    script.json
    fact_check.json
    workflow.json
    summary.json
```

Only artifacts that exist are exported. A research-only partial result has no
script or fact-check file. The database stays authoritative; CLI spending details
remain a ledger-derived view rather than being written into another accounting table.
The saved association is included in summary.json; detailed dollar amounts are
reported by the production command, not recalculated by export.

Expected provider/content failures preserve completed artifacts and skip downstream
work. Unexpected WorkflowExecutionError's saved partial result is reported safely,
without its private debug exception. If saving fails, the command emits the full
validated unsaved_run in recovery output; it does not rerun agents. Keep such output
private under ignored data/ and use repository.save_run for manual recovery. Export
or accounting errors identify an already saved run so it can still be inspected.

Exit 0 means execution ended normally, including revision_required or review_incomplete;
inspect status/findings before editorial action. Exit 1 covers invalid source/config
input, operational failure, storage/export/accounting failure, or unexpected workflow
error. Argparse syntax/choice errors exit 2. No automatic retries or corrections occur.
All outputs remain not_approved and not_authorized. A nonblocking factual review does
not establish factual certainty, duration suitability, or permission to publish.

## Verification scope and remaining work

Tests use injected compatible fake API clients and temporary databases. They verify
source loading/provenance, dry-run isolation, actual three-worker handoffs, shared
budget association, persistence/export, warnings/findings, usage accounting, safe
failures, and CLI argument validation. Real model instruction-following, narrative
quality, semantic fidelity to evidence, and first-pilot factual review remain owner
evaluation tasks. There is no automatic retrieval, storyboard, narration synthesis,
rendering, dashboard, rewrite loop, human approval execution, or publishing.
