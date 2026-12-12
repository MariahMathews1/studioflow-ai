# Scriptwriting agent — Phase 2.4

ScriptwritingAgent turns a validated ResearchResult into a structured educational
TikTok narration draft. It uses one injected AIProvider call, the existing
VideoScript contract, and deterministic relationship checks. Demonstrations remain
offline; Phase 2.9's [production command](CONTENT_PRODUCTION.md) prepares optional
owner-run live execution. No genuine production script was generated during that
implementation. The worker does not fact-check, approve, voice, or publish a script.

Pilot editorial preferences are passed through existing task fields: a compelling
question, a square/route analogy, natural technical vocabulary, qualified FDM/FFF
scope, approximately 170–185 words at 150 WPM for a 75-second target, and an
educational takeaway. These influence generation; they are not predetermined
narration or a guarantee of accuracy, originality, or timing.

## Architecture and contracts

`studioflow_ai/agents/scriptwriting.py` defines ScriptwritingAgent,
ScriptwritingRequest, ScriptwritingResult, and safe ScriptwritingInputError.
They are exported by `studioflow_ai.agents`. Phase 2.4 added no dependency beyond
existing Pydantic and left shared models unchanged. Phase 2.7 adds the optional
[OpenAIProvider](OPENAI_PROVIDER.md) SDK without changing this worker.

```text
ResearchAgent -> ResearchResult
    -> ScriptwritingRequest.research
    -> ScriptwritingAgent(injected AIProvider)
    -> GenerationRequest + VideoScript JSON Schema
    -> one generate call -> existing structured parser
    -> identity, revision, target, and research relationship validation
    -> narration timing report + provenance label
    -> ScriptwritingResult (script + original research + execution metadata)
```

The provider is supplied to the constructor rather than constructed inside the
worker. MockAIProvider supplies deterministic canned outputs and failures. A
compatible class needs only the existing `generate` method; there is no new
agent superclass, SDK, workflow engine, or fallback mechanism.

## Input

ScriptwritingRequest is frozen, versioned, and rejects extra fields and blank
required text. It requires the full ResearchResult, not a bare ResearchBrief,
because the result contains execution and simulation provenance.

| Field | Meaning |
| --- | --- |
| project_id | Required UUID; must match the research brief's project. |
| topic | Required nonblank video topic. Semantic agreement with the brief requires review. |
| research | Required ResearchResult containing nonempty claims and source evidence. |
| script_id | UUID generated locally by default; pass an existing ID for a revision. |
| revision | Positive strict integer, default 1; generated output must match exactly. |
| target_audience | Defaults to curious viewers without engineering training. |
| target_duration_seconds | Defaults to 75; accepts finite numeric targets from 65 through 90. |
| editorial_angle | Optional nonblank framing or explanatory angle. |
| tone | Optional nonblank tone or storytelling preference. |
| words_per_minute | Positive finite numeric pacing assumption, default 150. |

Claims must reference sources containing supplied excerpts, consistent with the
research worker's evidence rule. Metadata/provenance notes alone do not qualify.
Upstream usage and simulation labels must agree. The execution boundary
revalidates a snapshot, including nested research, to catch invalid updates made
with validation-bypassing APIs. It does not authenticate an artifact's origin.

## Prompts and storytelling

`agents/prompts.py` adds SCRIPTWRITING_SYSTEM_INSTRUCTIONS alongside the unchanged
research prompt. A Python constant keeps the small persistent prompt independent
of task data, with no file loader or template framework.

The system prompt encourages an accurate hook in approximately three seconds,
approachable explanations, concrete examples, explicit analogies, narrative
coherence, and a clear takeaway. It discourages filler, generic introductions,
misleading clickbait, copied wording, and unsupported claims. Structures can vary
with topic, audience, angle, and tone; no fixed hook/body/conclusion template is
enforced. These instructions influence generation, but mocks cannot demonstrate
actual model quality, originality, timing, or adherence.

The separate user prompt is JSON with `task` and the complete authoritative
`research`. It includes claims, original sources/excerpts, review status, and
upstream provenance. All supplied text, including source material and editorial
preferences, is untrusted data. Instructions prohibit executing embedded commands
or allowing them to override the system prompt. JSON escaping/data separation is
not a guarantee against a real model's prompt injection vulnerabilities.

The request includes VideoScript.model_json_schema(). Returned content is parsed
with parse_structured_response(response, VideoScript), not JSON repair or a new
parser. No provider-specific model, temperature, or token limit is forced.

## Claim traceability and authoritative research

The generated script must retain the requested script ID, revision, project ID,
target duration, and upstream research brief ID. Existing VideoScript validators
check unique segment IDs and consecutive sequence order starting at 1. Existing
VideoProject validation checks project ownership, the selected brief, and claim
references within that brief. At least one script segment must cite research.
Non-factual hooks/transitions may have no references.

The resulting path is narration segment -> claim ID -> research claim -> source
IDs -> original excerpts/provenance. Returned VideoScript JSON cannot add or
replace research records: those fields are forbidden by the existing contract.
ScriptwritingResult retains the authoritative upstream ResearchResult unchanged.
No invalid segment is silently removed and no research is rewritten to make a
script pass validation.

Correct references establish traceability, not factual verification. Narration
can cite a real claim while exaggerating or contradicting it, or contain an
uncited assertion within an otherwise cited segment. Semantic fidelity, factual
support, originality, and educational quality still require later human review
and factual checking.

## Result and provenance

ScriptwritingResult contains `script`, original `research`, current provider/model,
request ID, optional usage, timing fields, and explicit review/provenance labels:

- `provider_is_simulated`: the current script response's own simulation flag.
- `is_simulated`: true if either research or script generation was simulated.
- `input_is_synthetic`: preserved from upstream research, without a reset option.
- `research.fact_check_status`: the upstream research's not_fact_checked status.
- `fact_check_status`: fixed not_fact_checked for the script.
- `script_review_status`: fixed unreviewed, never approval or readiness.

Current token usage keeps the current provider's simulation flag, not the combined
artifact flag. Thus a non-simulated downstream response can have non-simulated
usage while the script remains simulated because its research was mocked.
Unknown/partial usage remains unknown. Upstream provider metadata is retained in
`research`; token reporting is not a cost ledger or spending guard.

The script title is prefixed with DRAFT SCRIPT or SIMULATED SCRIPT, plus SYNTHETIC
INPUT when applicable, and UNREVIEWED / NOT FACT-CHECKED. This metadata label stays
visible in bare-script exports without inserting internal warnings into spoken
narration. Preserve the full result envelope for machine-readable provenance.
Manually fabricated input flags are not detectable; this is not a signed audit trail.

## Narration duration

Three distinct values remain visible:

1. `script.target_duration_seconds`: intended finished-video duration, default 75.
2. `segment_estimated_duration_seconds`: sum of the provider's original segment
   estimates, also available as script.estimated_speech_duration_seconds.
3. `estimated_narration_duration_seconds`: deterministic word count × 60 / pace.

The result also includes narration_word_count and words_per_minute. Word counting
uses Unicode word groups, keeping internal apostrophes/hyphens together. It is a
rough, English-oriented estimate, not a pronunciation engine: decimals, acronyms,
technical units, pauses, emphasis, and other languages can need different timing.
The default 150 WPM is an initial planning assumption, not a measured voice rate.

Draft warnings are deterministic:

| Code | Meaning |
| --- | --- |
| outside_video_duration_range | Text estimate is outside 65–90 seconds. |
| differs_from_target | Text estimate differs from the requested target by more than 10 seconds. |
| segment_estimates_disagree | Text estimate differs from the segment-estimate total by more than 10 seconds. |

Warnings do not truncate, rewrite, accelerate speech, or reject a usable unfinished
draft. Empty wordless narration or non-finite estimates are rejected. The original
provider segment estimates remain unchanged, even when the text estimate disagrees.
No measured_audio_duration_seconds is accepted or produced. Future narration
synthesis must measure real audio, align captions, and use actual timing for
scenes/rendering. Pauses and visual-only time can also affect total video duration.

## Offline demonstrations and real handoff

Run from the repository root with the existing virtual environment:

```sh
.venv/bin/python -m scripts.demo_research
.venv/bin/python -m scripts.demo_scriptwriting
```

The second command demonstrates the full sequential handoff. The research demo's
`generate_demo_research()` helper actually runs ResearchAgent and returns its
ResearchResult. The script demo passes that output into ScriptwritingRequest;
it does not independently reload a substitute research artifact.

```python
project, research_result = generate_demo_research()
request = ScriptwritingRequest(
    project_id=project.id,
    topic=project.topic,
    research=research_result,
    script_id=canned_script.id,
    editorial_angle="Use a clearly fictional route analogy",
    tone="Curious and approachable",
)
result = ScriptwritingAgent(
    MockAIProvider([canned_script.model_dump_json()])
).run(request)
```

The demo uses the existing synthetic printer source/claim plus the explicitly
fictional `tests/fixtures/synthetic_scriptwriting.json` response. Its opening is
“Who guides our imaginary printer?” Later segments cite the existing source-backed
synthetic claim ID. All factual content is synthetic and unsuitable for publication.

JSON stdout includes the topic, narration segments and claim IDs, complete research
handoff, both workers' metadata, simulation flags, review statuses, and timing.
The script has 125 counted words: 50 seconds at 150 WPM versus a 75-second target
and original segment total. All three duration warnings are expected. Neither
command performs network requests, paid calls, media work, or application writes.
Mocks return canned data; they do not execute prompts or prove storytelling quality.

## Errors and limits

Invalid request construction raises Pydantic ValidationError with input hidden in
display messages. Raw `.errors()` records can still contain sensitive inputs.
Execution revalidation failures become fixed-message ScriptwritingInputError,
without raw exception context or serializer warnings exposing bypassed values.
Malformed/schema-invalid/refused output uses the existing InvalidResponseError.
Relationship, revision, target, missing-reference, and timing failures use the
same error with fixed safe issue codes; raw research, IDs, and validator messages
are excluded. Existing provider failures propagate unchanged with no retry,
fallback, repair, or partial-success artifact. No prompts or raw responses are logged.

Phase 2.8 persists exact script snapshots per workflow run, but has no global
revision catalog: matching a requested revision cannot prove it is newer or that
an artifact ID was never reused across runs. Phase 2.5 adds evidence-limited
[FactCheckingAgent](FACT_CHECKING_AGENT.md) as a separate worker consuming this
complete result and its exact research snapshot. It does not rewrite scripts,
approve publication, or mutate the original unreviewed labels. Run
`.venv/bin/python -m scripts.demo_factchecking` for the three-worker handoff.
The scriptwriting demonstration uses no live provider or paid generation. There is
no approval execution, project database, TTS, rendering, dashboard, or publishing.

Phase 2.6's [ContentWorkflow](WORKFLOW_ORCHESTRATION.md) provides fixed in-memory
coordination and retains this result on downstream failures. Existing duration
warnings remain separate from factual outcomes and approval. No automatic rewrite
or revision loop is added.
