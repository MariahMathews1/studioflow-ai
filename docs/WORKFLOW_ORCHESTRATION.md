# Workflow orchestration — Phase 2.6

ContentWorkflow coordinates the three specialized workers through one synchronous,
provider-independent entry point. It uses ordinary Python for ordering, state, timing, usage,
and failure handling. AI reasoning stays inside the existing workers/providers.
There are no retries, automatic revisions, scheduling, checkpoint recovery,
approval execution, or publication actions. Phase 2.7 optionally injects a live
OpenAI adapter with spending safeguards; all demonstrations remain offline and no
paid workflow was executed. See [OPENAI_PROVIDER.md](OPENAI_PROVIDER.md).
Phase 2.8 wraps this unchanged interface with PersistentWorkflowService and saves
terminal snapshots in a separate SQLite workspace; see [PERSISTENCE.md](PERSISTENCE.md).
Phase 2.9's [production command](CONTENT_PRODUCTION.md) constructs WorkflowRequest
from manually supplied real sources and editorial preferences, then calls that
same service. No workflow transitions or worker interfaces change. Explicit live
selection belongs to the command boundary; default execution is a no-write dry-run.

## Interface and responsibilities

```python
from studioflow_ai.workflows import ContentWorkflow, WorkflowRequest

workflow = ContentWorkflow(research_provider, script_provider, review_provider)
result = workflow.run(request)
```

Each argument implements the existing AIProvider protocol. Different providers may
be assigned independently, or the same instance may be passed for multiple stages.
The workflow constructs the existing ResearchAgent, ScriptwritingAgent, and
FactCheckingAgent with those dependencies; no vendor-specific behavior or LLM
manager chooses what runs next. Each executed stage calls its worker once.

The workflow validates input, starts a run, constructs typed requests, calls workers
in order, preserves returned artifacts, and maps factual outcomes to next actions.
It never reconstructs research from fixtures during execution or rewrites completed
content to make a later stage succeed. Existing worker validation may create its
own validated snapshots; identity, content, and provenance remain consistent.

## Typed contracts

Contracts live in `studioflow_ai/workflows/contracts.py`; execution is in
`content.py`. Public imports are exported from `studioflow_ai.workflows`.

| Contract | Responsibility |
| --- | --- |
| WorkflowRequest | Extends ResearchRequest, reusing topic, project, category, audience, duration, focus, sources/excerpts, and synthetic-input validation. Adds script ID/revision, editorial angle, tone, and pacing. |
| WorkflowStatus | Pending, three active stage states, three editorial terminal states, and failed. |
| StageExecution | Succeeded/failed/skipped stage, timestamps, monotonic elapsed duration, artifact ID reference, observed provider metadata/usage, and safe failure classification. |
| WorkflowEvent | Ordered sequence, kind, aware timestamp, state, optional stage, and fixed safe display message. |
| WorkflowUsageSummary | Separate actual/simulated known token subtotals and explicit stages with unknown input/output counts or response origin. |
| WorkflowResult | Run/project/script identity, terminal state, timing, one latest composed artifact, all stage/event records, usage, provenance, next action, and fixed lack of approval/authorization. |

WorkflowRequest defaults to 75 seconds, 150 WPM, a new script UUID, and revision 1.
Pass an explicit script ID/revision when matching canned responses or an existing
draft. Target duration remains 65–90 seconds. Sources need supplied excerpt evidence
under the existing research rules; metadata alone cannot satisfy the request.

Input construction raises Pydantic ValidationError with input hidden in display
messages. run() revalidates a snapshot, catching validation-bypassing updates, and
raises fixed-message WorkflowInputError before starting if input is invalid.

## States and transitions

A state machine makes the allowed next steps explicit:

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> researching
    researching --> scriptwriting
    scriptwriting --> fact_checking
    researching --> failed
    scriptwriting --> failed
    fact_checking --> failed
    fact_checking --> awaiting_human_review
    fact_checking --> revision_required
    fact_checking --> review_incomplete
```

Transitions are checked against a fixed table. Returned results are terminal
snapshots: synchronous execution has ended, although editorial work may remain.
Intermediate states appear in events. Result validation requires all three ordered
stage records. An editorial terminal state requires all stages to have succeeded;
a failed result requires a successful prefix, one failed stage, and skipped
downstream stages. JSON validation also checks artifact references, outcome mapping,
event order, usage, and simulation consistency. A missing stage cannot become
successful merely by changing a status string.

## Handoffs and compact artifact preservation

ResearchRequest is built from the workflow context. Its actual ResearchResult is
passed into ScriptwritingRequest. The returned scriptwriting artifact and the
original research result are passed into FactCheckingRequest with exact project,
script ID, and revision. Worker contracts enforce the brief and claim relationships.
The workflow checks returned handoff compatibility before committing a stage.

WorkflowResult stores only `latest_artifact`, using existing composed models:

- After research: ResearchResult.
- After scriptwriting: ScriptwritingResult, which already retains research.
- After fact checking: FactCheckingResult, which retains both upstream artifacts.

Read `result.research`, `result.scriptwriting`, and `result.factchecking` for available
results; these are properties, not extra serialized artifact copies. `result.failure`
similarly exposes the failed stage's classification. JSON stores the one composed
tree and stage artifact ID references. Existing nested worker contracts retain
their own composition; this workflow does not add three redundant top-level copies.
On failure all earlier successful artifacts remain reachable. No rejected partial
content is promoted into a completed artifact.

## Editorial outcomes and next actions

| Fact-checking outcome | Workflow status | Next action |
| --- | --- | --- |
| ready_for_human_review | awaiting_human_review | human_review |
| revision_required | revision_required | address_findings |
| incomplete_review | review_incomplete | complete_review |
| Operational failure instead of a completed review | failed | inspect_failure |

Every finding and correction remains in the original FactCheckingResult. The
workflow does not suppress uncertainty, rewrite scripts, or start a revision loop.
Script duration warnings remain in ScriptwritingResult separately: awaiting human
review can coexist with a narration-duration discrepancy. A nonblocking factual
review does not establish timing, visual quality, licensing, disclosure compliance,
or publication readiness. human_approval stays not_approved and publication_status
stays not_authorized in every workflow outcome.

## Events and time

Events record workflow startup, each stage startup/completion or failure, skipped
downstream stages, editorial outcome when available, and termination. Messages
are fixed text; they contain no topic, prompt, source excerpt, or exception message.
Sequence numbers establish order even when timestamps coincide.

SystemClock uses timezone-aware UTC wall time for timestamps and time.monotonic()
for elapsed durations. Wall-clock changes must not alter measured runtime. Skipped
stages have no start/end/duration or usage, rather than pretending to execute in
zero seconds. Tests inject a small clock implementing now() and monotonic(). There
is no blocking sleep, logging dependency, event bus, or live progress stream yet.

## Failures and unexpected bugs

Expected ProviderError subclasses and the three established agent input errors
become safe failure records. Codes distinguish authentication, rate limit, timeout,
invalid response, exhausted mocks, generic provider failures, and agent input
rejection. Advisory retryable flags are retained, but no retry occurs. Downstream
workers are not called, completed stages are preserved, and the result is failed.
Content findings requiring revision are normal completed reviews, not provider
failures.

Unexpected programming errors raise WorkflowExecutionError instead of returning a
normal review outcome. Its `result` contains a failed partial WorkflowResult with
an unexpected_error classification. Printed errors have a fixed message and no
raw exception chain. The original exception is retained only as `debug_exception`
for deliberate, trusted local debugging; it may contain private details and must
not be logged/serialized into dashboards. This keeps bugs diagnosable without
copying their messages or tracebacks into workflow records.

Invalid provider envelope implementations are programming errors; malformed JSON
inside a valid envelope is an expected InvalidResponseError from the existing
parser. No raw prompts, provider response content, or validation input/context are
stored in events/failure records. Full artifacts intentionally contain research
and narration for inspection and are not redacted public logs.

## Usage aggregation and unknowns

A small provider observer records only validated response metadata before the
worker parses/grounds content. This preserves provider/model/request ID and usage
even if response validation subsequently fails. It forwards the response normally
and neither stores raw content nor changes worker/provider interfaces.

Executed stages contribute each known input/output count once to either
actual_known_* or simulated_known_* subtotals, using the current response origin.
There is no misleading combined actual-plus-simulated total. A reported zero is
known; missing usage/components remain explicit in unknown_input_stages and
unknown_output_stages. Skipped stages do not contribute counts or unknowns.

If the provider raises before returning a valid response, provider/model/usage
cannot be inferred from the current interface. unknown_origin_stages records that
limitation. Missing counts do not mean free requests. Invalid metadata is not
trusted. WorkflowResult still has token totals rather than dollar fields. Phase 2.7
performs pricing/reservations in the OpenAI provider's separate spending ledger.
Share one ledger and budget_workflow_id among the three injected providers for
one run, with consistent limits. Its budget UUID is currently separate from the
orchestrator's run UUID. Phase 2.8 stores that explicit association with each saved
run and checks provider bindings before generation. Pre-envelope failures retain
spending reservations even when the observer cannot recover usage. No second cost
calculation or billing table is added to the workspace.

## Simulation provenance

Any observed simulated response makes the workflow simulated, including failed
content validation after a response. Later non-simulated responses cannot erase
earlier provenance. When no observed response is simulated but an executed stage
returned no response, is_simulated is null (unknown), not falsely asserted actual.
Synthetic-input status is retained from the request and checked against artifacts.
Simulated/synthetic results show UNSUITABLE FOR PUBLICATION. Provider usage keeps
its own origin even if the artifact depends on simulated upstream research.

## Offline demonstration

From the repository root:

```sh
.venv/bin/python -m scripts.demo_workflow
.venv/bin/python -m scripts.demo_workflow --json
```

The first command prints readable summaries; --json prints complete WorkflowResult
records. Both use ContentWorkflow itself, three separate MockAIProvider instances,
and the existing synthetic printer fixtures. Preparation only configures canned
inputs/responses; it does not manually run or chain agents outside the orchestrator.
Four scenarios are shown: awaiting_human_review, revision_required, a scriptwriting
timeout preserving research/skipping fact checking, and review_incomplete from an
omitted segment review. All content/verdicts are fictional and unpublishable.

The earlier research, scriptwriting, and fact-checking demo commands still work.
Tests exercise all demonstrations with socket/DNS entry points blocked and verify
that no paid calls, source retrieval, or application persistence is involved.

## Why plain Python, and what comes later

Three sequential workers and one small outcome branch fit explicit functions,
enums, and typed records. Conventional code is predictable, testable, and inexpensive;
an AI workflow manager would add uncertainty to operational decisions. No external
orchestration framework is justified now.

The returned stages/events now feed Phase 2.8's SQLite execution history and can
later feed dashboard monitoring. The persistence wrapper stores validated terminal
snapshots transactionally; it does not checkpoint a running workflow. Scheduling,
cancellation, concurrency, retries, crash recovery, and resume are absent.
Calling run() again starts a fresh run and consumes
the injected providers' next outcomes; it never resumes a partial execution.
Reconsider a framework only when real branching/recovery requirements justify it.
