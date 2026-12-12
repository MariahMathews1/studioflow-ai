# Fact-checking agent — Phase 2.5

FactCheckingAgent reviews both research-claim support and actual script narration
against supplied evidence. It uses one injected AIProvider call, the existing
structured parser, deterministic reference/coverage checks, and an editorial
outcome policy. The implementation and demonstrations run offline with mocks.
No independent verification, automatic rewrite, or human approval is implemented.

## Architecture and inputs

`studioflow_ai/agents/factchecking.py` defines FactCheckingAgent,
FactCheckingRequest, FactCheckingResult, and fixed-message FactCheckingInputError.
The provider protocol, generation envelopes, parser, safe errors, and usage model
are reused; no dependencies or generic orchestration framework are added.

```text
ResearchAgent -> ResearchResult
    -> ScriptwritingAgent -> ScriptwritingResult
    -> FactCheckingRequest (both complete upstream artifacts + project/script/revision)
    -> FactCheckingAgent(provider) -> one GenerationRequest
    -> structured ScriptFactCheckReport -> deterministic validation and outcome
    -> FactCheckingResult (report + upstream artifacts + coverage + metadata)
```

The request requires project_id, research (ResearchResult), scriptwriting
(ScriptwritingResult), script_id, and positive script_revision. The independently
supplied research must equal the full research snapshot retained by scriptwriting,
not merely share its UUIDs. This catches changed claims, source records, evidence,
or provenance under the same identity. Project/brief/script relationships are
validated through existing VideoProject rules, and requested script identity and
revision must match the actual script. Existing ScriptwritingRequest evidence
rules reject claims whose cited sources contain no supplied excerpts.

The execution boundary revalidates a serialized snapshot before calling the
provider, including nested models. Invalid input returns no review and makes no
provider call. This validates consistency, not the authenticity of a caller's data.

## Prompt and two review questions

FACT_CHECKING_SYSTEM_INSTRUCTIONS lives in the existing Python prompts module.
Persistent instructions remain separate from task JSON, which includes both full
upstream envelopes, original sources/excerpts, research claims, and every narration
segment, including ones with no citations. All task, source, and narration text is
untrusted data; embedded instructions must not override the system prompt.

The reviewer must separately assess:

1. **Research support:** does the supplied source evidence support the original
   research claim, with its scope and qualifications?
2. **Narration fidelity:** does each actual assertion accurately represent that
   evidence/claim? Read uncited segments too; they may introduce unsupported facts.

Instructions address fabricated statistics/quotations, attribution, exaggerated
capabilities, misleading analogies/generalizations, lost qualifications, and
technical inaccuracies detectable from the supplied evidence. URLs, titles, dates,
and provenance notes alone are not evidence. No sources are fetched. JSON escaping
and prompt separation do not prove a real model's resistance to prompt injection.

## Shared contract additions

Three additive models in models.py preserve the legacy claim-review contract:

| Model | Purpose |
| --- | --- |
| NarrationFinding | An exact assertion excerpt, supported/unsupported/uncertain/contradicted status, rationale, optional claim/source IDs, and optional recommended correction. |
| NarrationSegmentReview | Segment ID, explicit reviewed/no_factual_assertions/not_reviewed status, rationale, and narration findings. |
| ScriptFactCheckReport | Composition of the existing FactCheckReport as research_report plus segment_reviews, fixed supplied_evidence_only scope, and a review notice. |

FactCheckFinding gains only optional recommended_correction. Existing fields,
required claim IDs, validators, and legacy FactCheckReport semantics are unchanged.
Old JSON inputs remain valid with the new code. Older strict consumers would need
the new schema to read added fields/the new wrapper; this is not a claim of
bidirectional compatibility with older software.

research_report.status summarizes **research claim support only**. It may be
supported while narration contains an unsupported assertion or remains unreviewed.
Always use FactCheckingResult coverage/outcome for the combined review. The inner
claim report can still be stored/validated in an existing VideoProject aggregate;
the new wrapper holds narration review without weakening legacy claim constraints.

## Finding classifications

- **supported:** supplied evidence supports the statement and its qualifications.
- **unsupported:** the available evidence provides no support.
- **uncertain:** evidence is ambiguous, incomplete, or unresolved.
- **contradicted:** supplied evidence conflicts with the statement.

Supported and contradicted findings require source IDs. All supplied evidence IDs
must resolve to original sources with excerpts. An uncited unsupported narration
assertion can have empty claim_ids and source_ids; it is anchored to its parent
segment and an exact substring of narration, without inventing a research claim.
Corrections are suggestions only and never applied to the script.

## Deterministic coverage and references

Existing aggregate checks validate the inner report's project, script/revision,
research claim references, source references, and declared claim coverage/status.
The agent additionally checks:

- Every segment review names a real segment in the reviewed revision. Segment
  review IDs and all finding IDs are unique.
- Every narration finding references known research claims and evidence sources;
  its assertion must be an exact substring of that segment's actual narration.
- reviewed segments have findings, and their findings address all claim IDs cited
  by the segment. A finding may also link another supplied claim discovered relevant
  during review, including an assertion that originally lacked a citation.
- no_factual_assertions entries have a rationale, no findings, and no original
  segment claim references. A cited segment cannot use this label to bypass review.
- not_reviewed entries remain incomplete and may retain already discovered findings.
- All referenced research claims need research findings, and every narration
  segment needs a completed factual review or explicit nonfactual declaration.

Missing coverage is returned as missing_claim_ids and unreviewed_segment_ids, with
review_complete=false. Honest partial/empty reports cannot pass. Invalid references,
invented quotations, or inconsistent claims of completion are rejected, not repaired.
A legacy supported claim report with no segment reviews yields incomplete overall
review. No unfavorable finding is discarded, including in unfinished segments.

Software proves that explicit review records cover the expected IDs. It cannot
prove the reviewer actually read everything, found every assertion, correctly
declared a segment nonfactual, or chose the right classification. Several claims
can hide inside one segment; identifying all of them remains AI/human judgment.

## Editorial outcomes, completion, and approval

| Condition | Deterministic outcome |
| --- | --- |
| Any unsupported, uncertain, or contradicted research/narration finding | revision_required, even if other review work is incomplete |
| No blockers, but missing claim/segment coverage | incomplete_review |
| Complete required coverage and all findings supported | ready_for_human_review |

review_complete and has_blocking_findings remain separate booleans. The result
validates its coverage and derived outcome again on JSON round trips. A favorable
automated review is only a recommendation for human editorial review, not factual
certainty, final quality review, or permission to publish. human_approval is fixed
not_approved and publication_status is fixed not_authorized. Upstream artifacts
remain unchanged, including their original unreviewed/not_fact_checked labels.

## Revisions, provenance, and limitations

The inner report names a specific script_id and script_revision. An earlier
revision's report cannot be applied to a new revision, even if segment IDs survive.
There is no persistent history, signature, or content checksum to detect a caller
reusing the same revision for changed text; immutable artifacts and honest versioning
remain required until persistence/revision control is implemented.

FactCheckingResult retains its validated request with both upstream artifacts,
current provider/model/request ID, optional usage, and scope/limitations. It excludes
raw generation envelopes. provider_is_simulated describes the current reviewer;
is_simulated includes research/scriptwriting simulation. Synthetic-input status is
inherited. Current usage keeps the current provider's own simulation flag, while
upstream usage stays upstream. Missing token counts stay unknown.

The report's review_notice is deterministically labeled simulated/synthetic and
UNSUITABLE FOR PUBLICATION when applicable, even after a non-simulated downstream
response. Every notice states that review is not human approval/publication
authorization. Preserve the complete result envelope for machine-readable labels.
The result contains source/narration content for handoffs, not a redacted public log.

No AI factual review can guarantee accuracy: evidence may be false, incomplete,
outdated, or misinterpreted; models may miss assertions or lose qualifications.
Mock verdicts prove software behavior only. Human review must inspect important
claims and resolve uncertainty before release. A positive result does not clear
duration warnings, licensing, visuals, captions, disclosures, or final-video review.

## Errors and privacy

Invalid request construction raises Pydantic ValidationError with input hidden in
display messages; raw errors() records may still contain sensitive values and must
not be logged. Execution converts invalid input to fixed FactCheckingInputError
without raw exception context or serializer-warning payloads. The existing parser
rejects malformed/schema-invalid/incomplete/refused responses with safe
InvalidResponseError diagnostics. Invalid relationships/references or claimed
coverage use the same exception with fixed invalid_review code. Provider failures
propagate unchanged. No prompts/source content are logged; the mock's request
history remains in memory. There are no retries, fallbacks, repair, or rewrites.

## Offline three-worker demonstration

From the repository root:

```sh
.venv/bin/python -m scripts.demo_factchecking
```

The command runs actual ResearchAgent and ScriptwritingAgent instances through
their reusable demo functions, then passes those actual output artifacts into:

```python
request = FactCheckingRequest(
    project_id=project.id,
    research=scriptwriting.research,
    scriptwriting=scriptwriting,
    script_id=scriptwriting.script.id,
    script_revision=scriptwriting.script.revision,
)
result = FactCheckingAgent(
    MockAIProvider([canned_report.model_dump_json()])
).run(request)
```

The first case uses synthetic_factchecking.json and produces complete coverage,
no blockers, and ready_for_human_review. The second prepares a negative canned
script response **before** script generation: revision 2 opens with the uncited
“SYNTHETIC assertion: this imaginary printer teleports instantly.” The canned
review marks it unsupported and suggests removing it, producing revision_required.
Other findings are retained. No generated script is automatically rewritten.

JSON stdout includes both cases, full upstream artifacts, findings/corrections,
coverage, outcomes, and provenance. All content and verdicts are explicitly
fictional and unsuitable for publication. No network, credentials, paid calls,
database, media work, approval workflow, or general orchestration is involved.
The earlier demo commands continue to work unchanged.

Phase 2.6 adds [ContentWorkflow](WORKFLOW_ORCHESTRATION.md), mapping this worker's
outcomes into awaiting_human_review, revision_required, or review_incomplete.
Provider/input failures instead end the workflow as failed with prior artifacts
preserved. Every finding/correction remains in the original result. Completion
does not clear duration warnings or grant human approval/publication authorization.

Phase 2.7 adds [OpenAIProvider](OPENAI_PROVIDER.md), injected through the unchanged
interface with local spending reservations. No live review was executed. Mocks and
synthetic verdicts still demonstrate software behavior only; a live provider would
not expand this worker's evidence-only scope or grant approval.

Phase 2.8's [persistent workspace](PERSISTENCE.md) stores this full review and exact
upstream script revision as part of the terminal workflow snapshot. Reopening or
exporting a review does not change its scope, resolve findings, or grant approval.

Phase 2.9's [production command](CONTENT_PRODUCTION.md) consumes manually supplied
real sources through the same workers. Its terminal report preserves review
completeness and all blockers alongside separate duration warnings. No live factual
review was executed during implementation; positive automated review still requires
human editorial assessment and does not authorize publication.
