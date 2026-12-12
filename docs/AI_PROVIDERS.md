# AI providers — Phases 2.2 and 2.7

Phase 5.3 reuses this provider interface for VisualCompositionAgent. Its narrow
creative-only schema maps a disjoint tagged union from `oneOf` to supported `anyOf`
before the existing strict schema projection. Local Pydantic and full composition
validation remain authoritative. The CLI uses a single attempted call per new
execution UUID, zero retries, 8,192 output tokens and the existing $5/$0.50 ledger
limits. Plan/demo/show require no key or network. See
[VISUAL_COMPOSITION_AGENT.md](VISUAL_COMPOSITION_AGENT.md).

Phase 2.2 implements an offline language-model interface, deterministic mock,
generation envelopes, safe provider exceptions, and structured response parsing
in `studioflow_ai/providers/`. Phase 2.3 uses these interfaces in an offline
[ResearchAgent](RESEARCH_AGENT.md) without changing the provider layer.
Phase 2.4 also injects the same interface into
[ScriptwritingAgent](SCRIPTWRITING_AGENT.md), including an offline sequential demo.
Phase 2.5's [FactCheckingAgent](FACT_CHECKING_AGENT.md) uses the same one-call
interface and parser with ScriptFactCheckReport schema information.
Phase 2.6's [ContentWorkflow](WORKFLOW_ORCHESTRATION.md) accepts a provider per
worker, allowing independent choices while retaining the same interfaces.
Phase 2.7 adds an explicitly opt-in OpenAI Responses adapter and a persistent
spending-only ledger; see [OPENAI_PROVIDER.md](OPENAI_PROVIDER.md). Existing mock
execution and worker contracts remain unchanged. No paid request, web research,
automatic retry, or external orchestration framework was executed/introduced.
Phase 2.8's [persistent service](PERSISTENCE.md) receives providers from a factory
with one budget UUID per execution and saves its association with the terminal
workflow. Provider/agent contracts and accounting remain unchanged.

## Interface and dependency injection

`AIProvider` is a standard-library `typing.Protocol` with one synchronous method:

```python
def generate(self, request: GenerationRequest) -> GenerationResponse: ...
```

A protocol describes the methods an object must provide. A compatible class can
implement `generate` without inheriting from `AIProvider`; type checkers can check
that its signature matches. The protocol is not a runtime validator. Pydantic
validates the envelopes. An abstract base class would require explicit inheritance
and could enforce abstract methods at instantiation, but we have no shared
implementation or lifecycle that needs that machinery.

The interface keeps future consumers independent of vendor SDKs, response shapes,
and exception types. Dependency injection means passing a provider into a function
or constructor rather than constructing a vendor client inside each consumer:

```python
from studioflow_ai.providers import (
    AIProvider, GenerationRequest, GenerationResponse, MockAIProvider,
)

def generate_once(
    provider: AIProvider, request: GenerationRequest
) -> GenerationResponse:
    return provider.generate(request)

request = GenerationRequest(
    task="synthetic-example",
    system_instructions="Return synthetic test content only.",
    user_prompt="Return a placeholder for the printer pilot.",
    temperature=0,
    max_output_tokens=100,
)
provider = MockAIProvider(["SYNTHETIC printer placeholder."])
response = generate_once(provider, request)
assert response.content == "SYNTHETIC printer placeholder."
assert response.provider == "mock"
assert response.model == "mock-v1"
assert response.status == "completed"
assert response.request_id == "mock-1"
assert response.is_simulated is True
assert response.usage is None
assert provider.requests == (request,)
```

This helper only demonstrates injection; it is not a research or writing agent.
A future caller can receive a different implementation through the same argument.
Mocks make tests fast, reproducible, free, and independent of network availability.
They can reproduce unusual outputs and failures that live services cannot reliably
produce on demand.

## Request and response contracts

The three Pydantic models reject extra fields, non-finite numbers, and assignment
to fields. They are separate from the versioned editorial artifacts in `models.py`;
generation envelopes are not project artifacts and have no artifact schema version.
Their JSON serialization and validated deserialization use the usual Pydantic
`model_dump_json` and `model_validate_json` methods.

| Model | Fields and validation |
| --- | --- |
| GenerationRequest | Required nonblank `task`, `system_instructions`, and `user_prompt`; optional nonblank `model`, finite non-negative `temperature`, positive strict integer `max_output_tokens`, and `output_schema`. |
| GenerationResponse | Required string `content`, nonblank `provider` and `model`, and explicit `status`; optional `usage` and nonblank `request_id`; `is_simulated` defaults to false. |
| TokenUsage | Optional strict non-negative integer `input_tokens` and `output_tokens`; `is_simulated` defaults to false; derived `total_tokens` property. |

Identifiers are stripped. Instructions, prompts, and response content preserve
their whitespace. Empty response content is allowed so refusals and invalid
outputs can be represented. Status is `completed`, `length_limited`, or `refused`;
transport/provider failures raise exceptions instead. A completed envelope does
not imply that its content is valid JSON or factually correct.

Temperature has no universal upper bound here; a future adapter must validate
its model's supported settings and reject unsupported options explicitly. `None`
leaves an optional setting unspecified rather than choosing a hidden shared default.

`output_schema` is a JSON-compatible dictionary, normally produced by
`ResearchBrief.model_json_schema()` or another Pydantic contract. It describes
the requested shape and can contain `$defs` and `$ref`. It is not a Python class,
executable instruction, full JSON Schema validator, or guarantee of compliant
generation. Consumers separately supply the authoritative Pydantic class when
parsing. No vendor-specific schema dialect is selected in this milestone.

Frozen Pydantic fields do not deeply freeze `output_schema` dictionaries. The
mock takes deep snapshots for request history and returns isolated history copies.
Use validated constructors at trust boundaries; `model_construct` and
`model_copy(update=...)` can bypass validation. Avoid logging envelopes or raw
`ValidationError.errors()` records, which can contain sensitive inputs.

## Mock behavior and token usage

`MockAIProvider` takes a finite sequence of strings, `GenerationResponse`
envelopes, or `ProviderError` instances. Each call consumes one outcome. Strings
produce completed responses with `mock-v1`, sequential IDs starting at `mock-1`,
and unavailable usage. Envelopes configure content, model, status, usage, and
optional ID. The mock always changes the returned provider to `mock` and marks
the response and any usage as simulated; it preserves other configured metadata.
It does not modify the original envelope.

Request settings are recorded, not executed: the mock does not tokenize, obey
temperature or token limits, select the requested model, generate JSON from the
requested schema, or change canned content. Identical queues and calls produce
identical responses. Malformed JSON can be supplied as an ordinary string; schema
violations can be supplied as JSON with missing or incorrect fields. A new mock
instance starts a fresh sequence.

All calls appear in the `requests` tuple, including simulated failures and calls
after exhaustion. Exhaustion raises `MockResponsesExhaustedError` rather than
silently repeating content. History stays in memory and can contain sensitive
prompts; no request logging, file writes, or network access occurs.

```python
from studioflow_ai.providers import (
    GenerationResponse, MockAIProvider, ProviderTimeoutError, TokenUsage,
)

configured = GenerationResponse(
    content="SYNTHETIC response with invented usage.",
    provider="mock",
    model="mock-v1",
    status="completed",
    is_simulated=True,
    usage=TokenUsage(input_tokens=20, output_tokens=5, is_simulated=True),
)
provider = MockAIProvider([configured, ProviderTimeoutError()])
response = provider.generate(request)  # request from the first example
assert response.usage.total_tokens == 25
assert response.usage.is_simulated is True
```

Usage may be wholly unavailable (`usage=None`), or one component may be unknown.
`total_tokens` is available only when both counts are known; missing counts are
never converted to zero. Zero is a valid reported count. The total is a Python
property, excluded from serialized JSON to avoid inconsistent stored totals.
Response and usage simulation labels must agree.

ScriptwritingResult distinguishes the current response's provider_is_simulated
from its combined is_simulated artifact label. The latter also includes upstream
research simulation. Current TokenUsage describes the current provider response;
it must not be relabeled merely because upstream research was mocked. Upstream
usage/provenance remain in the retained ResearchResult.
FactCheckingResult follows the same distinction and includes all upstream
simulation in its combined artifact flag. A non-simulated reviewer cannot erase
synthetic/mock origins, and supported verdicts do not authorize publication.

ContentWorkflow observes only validated response metadata before agent parsing.
This preserves usage from a response even if its JSON/grounding later fails.
Failures before a valid response expose no provider/model/counts through the
interface, so those remain unknown. Workflow summaries aggregate each executed
stage once, keep known actual/simulated counts separate, and exclude skipped work.
Observers do not retain raw prompts or response content or change provider behavior.

The OpenAI adapter combines actual input/output counts with verified rates for
the provider and model, which may price input and output differently. Simulated
counts must never become real charges; unavailable usage must never imply a free
request. Token reporting alone is not a budget guard. Phase 2.7 separately reserves
estimated spending and settles known usage in SQLite; provider failures can still
incur charges and retain their reservations. Paid execution requires explicit owner
authorization and the opt-in live path, never an automatic switch from a mock.

## Errors and retry classification

| Exception | `retryable` | Meaning |
| --- | --- | --- |
| ProviderError | false | General or unclassified provider failure. |
| AuthenticationError | false | Credentials/access must be corrected. |
| RateLimitError | true | A later attempt might succeed. |
| ProviderTimeoutError | true | A later attempt might succeed; the earlier request may have completed remotely. |
| InvalidResponseError | false | Incomplete/refused response, malformed JSON, or contract-invalid data; inspect before a new attempt. |
| MockResponsesExhaustedError | false | Test configuration needs more outcomes. |

All exceptions derive from `ProviderError`. Classification is advisory, not a
retry policy or assurance of success. There are no automatic retries or sleeps.
A simulated error consumes exactly one queue entry and the next explicit call
uses the next entry. General failures default to permanent rather than guessing.

Exceptions use fixed messages and accept no arbitrary error-message string. Future
adapters must map SDK errors to these safe types without copying credentials,
prompts, request bodies, or vendor response text into messages or exception chains.
`InvalidResponseError.issues` retains error locations and type codes for debugging,
not raw input, validator messages, or context. Location names absent from the
expected model's JSON Schema properties (such as unknown extra fields or dynamic
mapping keys) are redacted. The parser raises outside its Pydantic exception handler so no raw
validation exception is retained as exception context. No logging is performed.

## Structured validation with the synthetic pilot

Run this offline from the repository root with `.venv` active:

```python
from pathlib import Path
from studioflow_ai.models import ResearchBrief, VideoProject
from studioflow_ai.providers import (
    GenerationRequest, MockAIProvider, parse_structured_response,
)

project = VideoProject.model_validate_json(
    Path("tests/fixtures/synthetic_pilot.json").read_text()
)
fixture_brief = project.research_briefs[0]
request = GenerationRequest(
    task="synthetic-printer-brief",
    system_instructions="Return synthetic test data only, as JSON.",
    user_prompt="Return the configured fictional printer research brief.",
    output_schema=ResearchBrief.model_json_schema(),
)
provider = MockAIProvider([fixture_brief.model_dump_json()])
response = provider.generate(request)
brief = parse_structured_response(response, ResearchBrief)
assert brief == fixture_brief
assert "SYNTHETIC" in brief.summary

# Project-level validation is a separate, explicit step.
snapshot = project.model_dump(mode="json")
snapshot["research_briefs"] = [brief.model_dump(mode="json")]
restored = VideoProject.model_validate(snapshot)
assert restored == project
```

`parse_structured_response` accepts only completed responses and runs the expected
model's `model_validate_json`. Malformed JSON (including Markdown fences) and
schema-invalid content raise `InvalidResponseError`; no JSON repair is attempted.
For example, `MockAIProvider(["{broken"])` simulates malformed JSON and
`MockAIProvider(['{"summary": "SYNTHETIC incomplete"}'])` simulates missing fields.
Inspect `error.issues` for location/type pairs such as `project_id`/`missing` or
an empty location/`json_invalid`.

Pydantic field and local model validators run, including `ResearchBrief`'s
claim-to-source checks. Parsing a standalone `VideoScript` cannot resolve a brief
ID it does not contain. Validate a `VideoProject` aggregate separately for project
ownership and references between artifacts. The provider layer performs no
project lookups or state transitions.

Response validation checks structure and declared relationships. Factual
verification checks whether genuine evidence actually supports a claim. The
fictional printer fixture passes structural checks but has no retrieved sources,
verified claims, or real approvals. Validation cannot prove source reliability,
truth, originality, or permission to publish. See [DATA_CONTRACTS.md](DATA_CONTRACTS.md)
and [CONTENT_GUIDELINES.md](CONTENT_GUIDELINES.md).

## Future integrations and limitations

OpenAIProvider implements the same `generate` method, translates supported generic
parameters/schema, maps safe errors and response statuses, and reports actual usage
or unknown components. Consumers receive it through unchanged dependency injection.
Its reported model comes from the API; is_simulated is false. Synthetic/upstream
simulation labels remain the workers' responsibility and cannot be erased.

The adapter adds fixed-message ProviderConfigurationError, RequestRejectedError,
InsufficientQuotaError, ProviderConnectionError, ProviderServiceError,
BudgetExceededError, and SpendingLedgerError. Connection/service failures are
potentially retryable; all other new errors require correction. No retry occurs.
Existing workflow classification treats these as ProviderError, preserving safe
generic operational failure behavior and the advisory retryable flag.

The current interface supports one synchronous text response, not streaming,
async calls, conversations, tools, multimodal output, batches, or concurrency.
Mock history is unbounded, in-memory, and intended for small serial tests. There
is no persistent project audit trail, tokenizer, retry engine, automatic source
retrieval, or publishing integration. The small spending ledger is separate from
workflow persistence. OpenAI's API-only schema projection does not change local
models or parsing. Completion statuses coarsen vendor-specific incomplete reasons;
see the adapter documentation for limits, verified rates, and exact smoke commands.

`tests/test_providers.py` covers envelopes, unknown/invalid usage, deterministic
queues, isolated request history, failures, exhaustion, retry classification,
JSON/schema rejection, Phase 2.1 compatibility, and execution with socket/DNS
entry points blocked. Run the complete suite and environment verification using
the commands in [README.md](../README.md).
