# OpenAI provider — Phase 2.7

Phase 5.4 scene orchestration uses this adapter and ledger unchanged. Each scene is
a bounded zero-retry call under one shared visual-operation budget UUID. Initial
maximum calls equal storyboard scene count; at most one explicitly requested extra
attempt per scene can be granted without resetting costs. The $5 monthly/$0.50
operation allowances and original three-worker three-call default remain unchanged.
See [SCENE_COMPOSITION_WORKFLOW.md](SCENE_COMPOSITION_WORKFLOW.md) for dry-run cost
estimates, provenance, persistence and live opt-in. No paid call was made in 5.4.

The optional `OpenAIProvider` implements the existing synchronous `AIProvider`
protocol using the official Python SDK and Responses API. Mock demonstrations
remain the default. No paid requests or real credential inspection were performed
during implementation. After Phase 2.7, the owner reported a successful live smoke
test: gpt-6.1-terra, 71 input / 17 output tokens, "StudioFlow connection OK",
structured validation successful, reservation settled. Estimated USD was 0.002416;
locally accounted USD was 0.000156. This owner-reported result verifies that bounded
connection test, not a full content workflow or generation quality. Phase 2.8 makes
no live requests and does not inspect or alter that spending history.
Phase 2.9 adds the owner-run [content production command](CONTENT_PRODUCTION.md),
also developed/tested without live requests. It injects this adapter unchanged,
with 8,192 maximum output tokens per worker, shared ledger/budget binding, and
fixed $5/$0.50/three-attempt defaults. Existing smoke behavior remains unchanged.

## Installation and secure configuration

From the repository root, select the Node PATH in README, activate `.venv`, and run:

```sh
uv sync --locked
```

`openai>=2.54,<3` is locked to **2.54.0**. The installed SDK's Responses signature,
cache-control types, response models, and actual request serialization were checked
offline with fake responses and an HTTP MockTransport. No new test framework or
dotenv dependency is required. Importing providers or using mocks reads no API key.

API usage has separate billing from a ChatGPT subscription. Any promotional API
credits depend on the account; do not assume subscription access pays API charges.
See [OpenAI billing guidance](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform).

The owner can create an API key in the OpenAI platform and enter it privately in
an interactive **zsh** terminal. The following prompt hides input and avoids putting
the key value in the command or shell history:

```sh
read -rs 'OPENAI_API_KEY?OpenAI API key (hidden): '
export OPENAI_API_KEY
printf '\n'
```

Do not paste keys into source, commands containing literal credentials, chat,
fixtures, logs, or Git. Do not echo the variable. Remove it from that shell with
`unset OPENAI_API_KEY` when finished. The application does not load `.env`.
`.env.example` documents placeholders and optional nonsecret smoke-test limits.
The real SDK client is constructed only when `allow_live=True` and `generate` is
called; it reads only `OPENAI_API_KEY` for authentication and fixes the official
API endpoint. Injected compatible clients are the offline testing seam.

## Interface and model selection

```python
from pathlib import Path
from uuid import uuid4
from studioflow_ai.providers import OpenAIProvider, OpenAISettings, SpendingLedger

budget_id = uuid4()  # One shared allowance across all three workers in ONE run.
ledger = SpendingLedger(Path("data/spending.sqlite3"))
provider = OpenAIProvider(
    ledger=ledger, budget_workflow_id=budget_id,
    settings=OpenAISettings(model="gpt-6.1-terra"),
    allow_live=True,  # Explicit owner authorization is required before calling.
)
# Construction makes no request. provider.generate(request) would be billable.
```

Settings select the default model, reasoning effort, timeout, and token bounds.
Terra's supported efforts are none/low/medium/high/xhigh/max. We explicitly default
to `none`, rather than the vendor's medium default, for this bounded first adapter.
Temperature is omitted unless supplied and is accepted only at effort `none`,
between 0 and 2. Unsupported combinations fail before reservation or API execution.
See [Terra's model reference](https://developers.openai.com/api/docs/models/gpt-6.1-terra)
and [parameter compatibility](https://developers.openai.com/api/docs/guides/deployment-checklist).

An override in GenerationRequest.model must match the configured model. Another
model requires matching, explicitly verified `ModelPricing`, `OpenAIModelPolicy`,
and `OpenAISettings`; a model name alone never inherits Terra pricing. Capability
records are configuration, not automatic model discovery or proof of availability.
Do not copy Terra's policy/rates to another model without checking its documentation.

## Request and response mapping

| Existing field or behavior | Responses API mapping |
| --- | --- |
| system_instructions | Top-level `instructions`; never merged with task text. |
| user_prompt | A separate user message in `input`. |
| task | Local purpose label; not sent as public metadata. |
| model | Configured model, checked against optional request override. |
| temperature | Sent only when explicitly supplied and compatible. |
| max_output_tokens | Positive request bound, or 4,096 by default; cannot exceed configured bound (configuration ceiling 8,192). Includes reasoning and visible output. |
| output_schema | `text.format={type: json_schema, name: studioflow_output, strict: true, schema: ...}`. |
| SDK behavior | Zero retries, 60-second timeout (configurable up to 120), synchronous nonstreaming execution. |
| Storage/features | `store=False`, `background=False`, `tools=[]`, `tool_choice=none`, default service tier, disabled truncation. No conversations, search, external tools, fast tier, or other billed extras. |

Terra supports explicit prompt-cache control. We send
`prompt_cache_options={"mode":"explicit"}` and no breakpoints: this disables cache
reads/writes, avoiding separate cache-write pricing. Do not replace it with a
deprecated retention assumption or remove it without updating accounting.
See [official caching behavior](https://developers.openai.com/api/docs/guides/prompt-caching).

The response maps to GenerationResponse(provider=`openai`, actual returned model,
raw output text, nonsimulated usage). `_request_id` is preferred; response `id` is
the fallback identifier. Completed responses remain completed even if their text
is malformed JSON: the existing structured parser then rejects it. Refusals map
to refused with empty content; incomplete responses map to length_limited. The
existing envelope cannot preserve every vendor incomplete reason; this status is
a coarse non-success signal, including content filtering, and always fails agent
structured parsing. Other failed/invalid envelopes raise InvalidResponseError.
Only the configured model or its dated snapshot can use its pricing record;
an unexpected returned model fails with its spending reservation retained.

## Structured output and local validation

The API-only schema projection follows the
[supported JSON Schema subset](https://developers.openai.com/api/docs/guides/structured-outputs):

- Require an object root, all object properties required, and closed objects.
- Strip Pydantic defaults. Existing nullable unions stay nullable; other defaulted
  properties must be explicitly emitted and do not gain permission to return null.
- Convert `const` to a one-value enum. Remove only `format: uri`, which is absent
  from the supported format list; local HttpUrl validation still applies.
- Preserve definitions/references, enums, supported UUID/date formats, numeric
  bounds, lengths, array bounds, and descriptions. Reject unknown constructs or
  external references rather than silently weakening them.

Shared Pydantic models are unchanged. The existing parser and agent checks remain
authoritative for schema version, relationships, source equality, ordering,
coverage, revision identity, editorial outcomes, and provenance. No JSON repair
or editorial rule relaxation is introduced. General-purpose schemas, fine-tuned
models, and service schema-size limits are not fully prevalidated locally: an API
schema rejection is a safe permanent request error. Structural validation never
proves a claim true, nor does using a real model make synthetic evidence genuine.

## Spending safeguards

Default limits are **$5/month**, **$0.50 per budget workflow**, **3 generation
attempts per budget workflow**, and **0 automatic retries**. These are a small
language-model allocation within the project's strictly-under-$50 total operating
budget; they do not track other tools or accounts. Smoke-test environment overrides:

```sh
export STUDIOFLOW_LLM_MONTHLY_BUDGET_USD=5.00
export STUDIOFLOW_WORKFLOW_ALLOWANCE_USD=0.50
export STUDIOFLOW_MAX_CALLS_PER_WORKFLOW=3
```

Programmatic callers pass BudgetLimits to SpendingLedger instead. The smoke
command reads these nonsecret settings only on its explicitly live path. Provider
selection is explicit Python injection or `--provider openai --live`, not an
environment setting that could silently activate live calls.

The pricing record stores model, Decimal rates, source URL, and verification date
**2026-12-11**: standard Terra input **$1/million**, output **$5/million**, confirmed
against [official pricing](https://developers.openai.com/api/docs/pricing). These
rates apply to the selected standard tier with caching disabled and short context.
Cached input, cache writes, long context, residency premiums, fast tier, tools,
storage, taxes, currency conversion, and other products need separate pricing
before enabling them. Recheck prices before real use; verification is not automatic.

The conservative input estimate uses the UTF-8 byte length of the entire serialized
API payload (instructions, task text, projected schema, request options), plus
1,024 tokens of protocol headroom. This costs more than a typical chars/4 estimate
and needs no tokenizer dependency. Inputs estimating above 64,000 tokens are
rejected, well below Terra's long-context pricing threshold. Maximum output is
explicitly bounded. Estimated USD = (input estimate × input rate + output limit ×
output rate) / 1,000,000, calculated with Decimal.

Before every call, SQLite atomically checks monthly exposure, workflow exposure,
and attempted-call count, then commits a reservation. Reservations contain only
IDs, UTC month/time, model, pricing snapshot, amounts, usage counts, and state.
No keys, sources, prompts, or response content are stored. One shared ignored file
`data/spending.sqlite3` survives process restarts. SQLite is justified here for
atomic check-and-reserve; project artifacts/workflows still have no persistence.

Known complete usage settles the reservation to usage-based cost. Output tokens
already include reasoning tokens, so reasoning details are never added again.
Missing/partial/invalid usage retains at least the reservation (or a larger known
partial-cost lower bound). API errors and crashes retain the pending reservation,
even authentication errors: no unproven refunds. Unknown old-month entries also
encumber later months until deliberately reconciled in future tooling. Complete
known entries roll over by UTC request-start month; workflow call counts never
reset across restarts. A reported overrun is recorded honestly and blocks future
requests as applicable; it cannot undo a charge already incurred.

Limitations: tokenization/hidden overhead are estimates, timeouts can complete
remotely, bills can arrive late, and billing-month boundaries can differ. Known
usage is valued at the stored rates, not a vendor invoice. Changing ledger files,
deleting records, inconsistent limits, multiple machines, other apps/accounts, or
stale prices can defeat local accounting. Use one ledger and consistent settings;
do not delete unresolved reservations to unblock calls. No reconciliation/refund
CLI or dollar fields in WorkflowResult exist yet. **These safeguards are not
guaranteed vendor-side spending limits.** Review the platform's actual billing too.

## Error handling and observation

SDK failures become fixed-message ProviderError subclasses: AuthenticationError,
RateLimitError, InsufficientQuotaError, ProviderTimeoutError,
ProviderConnectionError, RequestRejectedError, ProviderServiceError, or
InvalidResponseError. BudgetExceededError, SpendingLedgerError, and
ProviderConfigurationError block unsafe local execution. Rate limits, transport
failures, timeouts, and server failures are potentially retryable; quota/auth/
configuration/rejected responses are permanent until corrected. No retry happens.
SDK messages, bodies, keys, and raw exception chains are not exposed.
Do not enable SDK/HTTP debug logging when processing sensitive prompts or evidence.

Usage settles before mapping/parsing content. Completed/refused/incomplete valid
envelopes reach the workflow observer before agent validation, retaining usage
even on local JSON/editorial failure. Pre-envelope SDK failures have unknown stage
usage through the existing interface; the ledger still holds their reservation.
Invalid response envelopes may settle known ledger usage without making that
metadata available to WorkflowResult. Do not invent missing counts.

## Dry-run and opt-in smoke test

No credentials, network, reservation, or ledger creation:

```sh
.venv/bin/python -m scripts.smoke_openai
.venv/bin/python -m scripts.smoke_openai --provider openai
```

The current dry-run estimates 1,776 input tokens, 128 maximum output tokens, and
**$0.002416** under the verified rates. This is an estimate, not a promised charge.
Only after configuring credentials and approving expense, the owner may run:

```sh
.venv/bin/python -m scripts.smoke_openai --provider openai --live
```

This authorizes exactly one bounded generation, validates the expected simple
message, and prints provider/model/request ID, actual reported token counts, the
estimate, and local accounting. It exits 1 with a safe error on failure, with no
retry. Its new budget UUID is independent of other smoke runs; the monthly ledger
remains shared. `--live` alone is rejected. No live command was executed in this
milestone. Neither this smoke test nor its result is research or publishing approval.

## Workflow preparation and remaining work

Create separate OpenAIProvider instances for each worker if desired, sharing the
same SpendingLedger and budget_workflow_id, then inject them unchanged into
ContentWorkflow(research_provider, script_provider, review_provider). Reuse one
budget scope only for that single run; a new intended run needs a new scope. The
ledger's budget UUID is currently separate from ContentWorkflow's generated run
UUID; Phase 2.8's [PersistentWorkflowService](PERSISTENCE.md) now saves that explicit
mapping and validates shared ledger/budget bindings before generation. Unknown API failures
continue to stop the workflow and preserve upstream artifacts.

Do not execute a complete paid workflow in Phase 2.7. Future live printer research
must use real, manually supplied evidence; existing synthetic fixtures remain
offline test data. Availability was owner-verified for the smoke test; actual model instruction-following, source
fidelity, originality, factual review, and duration still need owner evaluation.
Human approval and publication authorization remain explicit separate gates.
No automatic web retrieval, rewrites, approval execution, media, or publishing exists.

Reference: [official Python SDK](https://github.com/openai/openai-python),
[API quickstart](https://developers.openai.com/api/docs/quickstart).
