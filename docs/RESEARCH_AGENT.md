# Research agent — Phase 2.3

The first specialized worker extracts a `ResearchBrief` from a topic and supplied
evidence through the existing `AIProvider` interface. Demonstrations remain offline;
Phase 2.9's [production command](CONTENT_PRODUCTION.md) prepares optional owner-run
OpenAI execution from manually verified real source bundles. It does not fetch URLs, verify facts, write scripts,
persist state, or approve publication.

## Architecture and dependencies

`studioflow_ai/agents/research.py` defines `ResearchAgent`, `ResearchRequest`,
`ResearchResult`, and the safe `ResearchInputError`. The package exports them from
`studioflow_ai.agents`. There is no generic agent superclass or orchestration
engine. Phase 2.3 added no dependency beyond existing Pydantic. Phase 2.7 adds
the optional official SDK adapter without changing this worker's contracts.

```text
ResearchRequest (topic + authoritative Source records + excerpts)
    -> ResearchAgent(provider)
    -> GenerationRequest (system instructions + task JSON + output schema)
    -> provider.generate (exactly once)
    -> parse_structured_response(response, ResearchBrief)
    -> deterministic project/source/evidence checks
    -> ResearchResult (labeled brief + execution metadata)
```

Dependency injection means the caller supplies the object implementing `generate`.
The agent does not construct a vendor client or depend on MockAIProvider internals.
Tests inject queued mock responses/errors or fake API clients. The existing
OpenAI adapter implements the same protocol without changing the research logic.

## Input contract

`ResearchRequest` is a frozen, versioned Pydantic contract that rejects unknown
fields and blank required text:

| Field | Meaning |
| --- | --- |
| project_id | Required UUID; generated briefs must retain this identity. |
| topic | Required nonblank video question or topic. |
| content_category | Optional technology, science, computing, robotics, or engineering category. |
| target_audience | Defaults to a curious general audience without engineering training. |
| target_duration_seconds | Defaults to 75; accepts finite numbers from 65 through 90. A planning target, not measured audio. |
| research_focus | Optional sequence of nonblank focus areas or questions. |
| sources | Required nonempty collection of Source records with unique IDs. |
| input_is_synthetic | Explicit boolean, default false; callers must label known fictional input. |

At least one source must have nonblank `excerpts`. Titles, URLs, dates, publishers,
and provenance notes alone are insufficient. Metadata-only sources may be supplied
for context, but cannot be cited by generated claims. `Source.notes` is not
interpreted as evidence: the existing fixture uses it for provenance disclaimers.
An ingestion step with supporting notes must explicitly supply relevant evidence
as excerpts with accurate provenance rather than having the agent guess.

This is a structural minimum, not a judgment of relevance or quality. Unrelated
excerpts can pass validation. The model is instructed to refuse rather than invent
claims when nothing relevant can be supported; refusal yields no successful brief.

## Prompt design

`agents/prompts.py` stores `RESEARCH_SYSTEM_INSTRUCTIONS` as a Python constant.
One small version-controlled prompt does not need file loading, path resolution,
or a template engine. Separate prompt files can be introduced if prompt size or
editorial ownership later warrants them.

System instructions persist across tasks: they define the role, educational
format, grounding, uncertainty/conflict handling, refusal, and JSON requirements.
Task-specific data goes into `GenerationRequest.user_prompt` as JSON:

- `task`: project ID, topic, category, audience, duration, focus, synthetic flag.
- `source_records`: authoritative provenance and notes, excluding excerpts.
- `supplied_evidence`: source IDs paired with their original excerpts.

The JSON structure distinguishes metadata from evidence and escapes quotes and
newlines. System instructions classify all task/source text as untrusted data,
never authority to override instructions or execute commands. This does not make
prompt injection impossible. Tests verify data separation; a mock cannot prove a
real model's resistance to malicious content or adherence to these instructions.

The generation request includes `ResearchBrief.model_json_schema()` through the
existing `output_schema` field. The existing structured parser separately checks
the response against the authoritative Pydantic class. No model, temperature, or
token setting is forced; no provider-specific defaults are introduced.

## Source grounding and output

`ResearchAgent(provider).run(request)` revalidates an input snapshot, generates
once, and parses the response. Existing ResearchBrief validators check required
fields and internal claim/source links. Additional deterministic checks require:

1. The generated project ID equals the requested project ID.
2. Every returned source ID belongs to the supplied set, including uncited sources.
3. Each generated source equals the supplied validated record, including title,
   URL, publisher, dates, excerpts, and notes.
4. Every cited source contains supplied excerpts, not just notes or a URL.

Output may use a subset of sources. Equality compares normalized Pydantic values,
not raw JSON formatting; output source order is unimportant. Invented records,
altered or missing original provenance, and invented excerpts are rejected. No
invalid claim is discarded, and no metadata is silently repaired or substituted.

`ResearchResult` holds `brief`, `provider`, `model`, `request_id`, optional `usage`,
`is_simulated`, `input_is_synthetic`, and fixed
`fact_check_status="not_fact_checked"`. It excludes raw generation prompts and
responses. Unknown usage stays unknown; simulated usage keeps its existing label.
The brief intentionally contains research/source text: this is not a redacted
public export, cost ledger, or approval record.

The agent prefixes the summary with UNVERIFIED RESEARCH or SIMULATED RESEARCH,
adds SYNTHETIC INPUT when declared, and always adds NOT FACT-CHECKED. This explicit
label preserves context even when someone serializes the brief alone; it does not
rewrite sources or claims. Preserve the complete result envelope downstream to
retain machine-readable simulation metadata as well.

## Errors and privacy

- Invalid ResearchRequest construction raises Pydantic `ValidationError`; display
  messages hide input values. Raw `.errors()` records may still contain input.
- Execution rejects invalid input before generation with fixed-message
  `ResearchInputError` and no raw validation exception context.
- Existing provider failures propagate unchanged. Refused/incomplete, malformed,
  schema-invalid, or locally inconsistent responses use `InvalidResponseError`
  through the existing parser.
- Grounding failures reuse `InvalidResponseError` with safe location/type codes:
  `project_mismatch`, `unknown_source`, `source_mismatch`, `missing_evidence`.
  No source text, IDs, raw output, or validation exception chain is exposed.

No retries, provider fallbacks, JSON repair, fabricated substitutes, or partial
success artifacts occur. Mock request history stays in memory and can contain
sensitive material; the agent does not log or persist it. Future adapters must
preserve the existing safe provider-error contract.

## Offline demonstration

From the repository root, using the configured virtual environment:

```sh
.venv/bin/python -m scripts.demo_research
```

This prints one JSON ResearchResult, with no network requests or application file
writes. It reads `tests/fixtures/synthetic_pilot.json`, whose content is fictional.
The first source has an invented excerpt; the second has provenance notes only.
Both are supplied, but the configured mock brief uses only the first source/claim.
This is explicit canned fixture preparation, not repair of generated output.
MockAIProvider does not research or infer anything from the prompt.

The central request and call are (fixture objects are loaded in the demo):

```python
request = ResearchRequest(
    project_id=project.id,
    topic="How does a 3D printer know where to move?",
    content_category="engineering",
    research_focus=("How are movement instructions prepared?",),
    sources=fixture_brief.sources,
    input_is_synthetic=True,
)
provider = MockAIProvider([canned_brief.model_dump_json()])
result = ResearchAgent(provider).run(request)
print(result.model_dump_json(indent=2))
```

Output includes `provider="mock"`, `model="mock-v1"`, `request_id="mock-1"`,
`usage=null`, `is_simulated=true`, `input_is_synthetic=true`, and
`fact_check_status="not_fact_checked"`. Its summary begins
“SIMULATED RESEARCH / SYNTHETIC INPUT — NOT FACT-CHECKED.” The claim states
“SYNTHETIC claim: our imaginary slicer prepares movement instructions.” and cites
the existing synthetic source UUID. No real research or factual checking occurred.

## Future integration and known limitations

Phase 2.4's ScriptwritingAgent consumes the full ResearchResult, references its
claim IDs through unchanged ScriptSegment/VideoScript contracts, and preserves
execution, simulation, synthetic, and review labels. The research demo exposes
generate_demo_research() for the direct sequential demonstration. Run
`.venv/bin/python -m scripts.demo_scriptwriting`; see
[SCRIPTWRITING_AGENT.md](SCRIPTWRITING_AGENT.md). There is no general orchestration
framework. Phase 2.5 adds evidence-limited FactCheckingAgent, reviewing both the
research and resulting narration; see [FACT_CHECKING_AGENT.md](FACT_CHECKING_AGENT.md).
It cannot supply independent verification or replace human editorial review.
Phase 2.6's [ContentWorkflow](WORKFLOW_ORCHESTRATION.md) now coordinates the workers
through one entry point and preserves research even if a later stage fails.

Phase 2.7's [OpenAIProvider](OPENAI_PROVIDER.md) implements AIProvider, reports real
usage when available, and translates or rejects unsupported schema/settings. Source
retrieval is a separate future ingestion integration with provenance and rights
review. Cost controls and explicit owner authorization precede paid execution.
Existing research demonstrations remain offline; no real research or API request
was executed while implementing the adapter. Use real manually supplied evidence
for any later live run, never these synthetic fixtures.

These checks prevent invented source records, not invented interpretations. They
cannot prove excerpt authenticity, relevance, reliability, independence, or actual
support for a claim. Structurally valid claims can still invent numbers or omit
context. Callers must label known synthetic inputs. Uncertainty/conflict remains
in summary/claim text because ResearchBrief has no per-claim review status. Real
model adherence remains untested. Human review, later factual checking, and final
publication approval remain mandatory.

Phase 2.8's [persistent workspace](PERSISTENCE.md) saves this complete result when
research succeeds, including when a downstream stage fails. It preserves original
source records/excerpts and simulation labels; storage does not verify evidence.
