# Visual Composition Agent — Phase 5.3

Phase 5.4.1 adds [text-fitting reliability](TEXT_FIT_RECOVERY.md): safe diagnostics,
tested catalog guidance and a finite local pass that changes only layout/supported
typography, never wording. Every corrected configuration passes the unchanged full
validator. No automatic provider retry, factual approval or renderer change.

Phase 5.4 implements the recommended [scene-based alternative](SCENE_COMPOSITION_WORKFLOW.md)
while preserving all Phase 5.3 commands and contracts. Its initial call allowance
matches the storyboard scene count; explicit finite replacements share the original
budget and costs. The one-request capacity limitation below still applies to the
original `generate` path. Scene generation uses a configurable 4,096-token default.

VisualCompositionAgent is LogicFrame's fifth specialized AI worker, following the
research, scriptwriting, fact-checking and storyboard workers. It translates a
saved storyboard into the existing `studioflow.visual-composition.v1` contract.
It creates data, never React, JavaScript, CSS, assets, URLs or executable expressions.
The generic renderer and all ten component adapters remain the rendering authority.
No live request was made during implementation.

## Interface and handoff

```python
from studioflow_ai.providers import MockAIProvider
from studioflow_ai.visual import VisualCompositionAgent
from studioflow_ai.visual.demo import demo_inputs

request, draft = demo_inputs()  # explicitly synthetic, no audio measurement
result = VisualCompositionAgent(
    MockAIProvider([draft.model_dump_json()])
).run(request)
print(result.composition.model_dump_json(indent=2))
```

`VisualCompositionRequest` composes a saved `StoryboardResult`, a reused
`StoryboardRequest` context, an exact `ApprovalRecord`, and a new execution UUID.
The context supplies the approved script, research, narration manifest and channel
style without introducing parallel upstream contracts. It checks project/workflow,
storyboard ID, script ID/revision/hash, approval identity and snapshot, narration
fingerprint/hash, and simulation/synthetic provenance. Reassembling the saved
storyboard from its creative fields and narration rejects edited timing or cues.
The default channel tokens are required because the current generic renderer has
fixed tokens; unsupported channel overrides fail before generation.

For saved production inputs, the service reuses the storyboard input loader. It
loads the workspace run and approval and verifies the saved narration files/hashes.
The agent itself validates supplied snapshots, not filesystem ownership or human
identity. Approval is the existing narration-development approval of the script;
it is **not approval of the new composition**.

Dependency injection means `VisualCompositionAgent(provider)` has no SDK client or
credential dependency. Any synchronous `AIProvider` can supply its one response.
Mock generation is offline. OpenAI generation uses the existing provider, parser,
usage contracts and persistent spending ledger.

## Prompt and structured generation

Persistent system instructions live in `agents/prompts.py`, beside the other
workers' instructions, so prompt changes are reviewed with code. Task-specific
JSON contains narration once per scene, storyboard beats and their authoritative
durations, relevant claims/evidence, channel design, catalog capabilities and
limitations, and two deterministically selected, validated examples. Duplicate
catalog property tables are omitted because the output schema already carries
their types and bounds. Example identities/timing are omitted. All supplied data,
including examples, is explicitly untrusted and never executable instructions.

Instructions encourage hierarchy, continuity, meaningful motion, varied layouts,
readability, qualification preservation and visible illustrative labels. They
prohibit inventing renderer features or scientific claims. Prompts encourage
quality; they cannot guarantee originality, factual fidelity or appealing design.

`CompositionDraft` contains only `title` and `scenes`, reusing the existing
`SceneComposition`/`VisualElement` models. Identity, frame timing, composition ID,
notice and provenance are assembled deterministically. The AI cannot replace
approved narration or select absolute times. Animation remains fractions of
authoritative beats.

The provider-specific schema replaces **only** the component union's `oneOf` with
`anyOf` and removes its `discriminator` annotation. Every branch has a distinct
literal type tag, checked against the catalog before projection, so the branches
remain disjoint. This addresses the supported union form in OpenAI's
[Structured Outputs schema subset](https://developers.openai.com/api/docs/guides/structured-outputs#supported-schemas).
The existing OpenAI strict-schema adapter then handles defaults/required fields
and nullability. Local discriminated-union parsing and full composition validation
remain unchanged. Generated cross-language contracts are unchanged and never
hand-edited. Large prompts/output and model schema acceptance remain practical
limitations; fake-client tests cannot establish live model acceptance.

## Validation versus creative review

One provider response is parsed through the existing structured parser. The agent
assembles the authoritative identity and validates against the matching storyboard
outline using all existing Python rules. Invalid output is rejected unless the
finite local text-fit pass satisfies those same rules; no text is filtered or rewritten.
Fixed rule codes survive in safe `InvalidResponseError`
issues and saved failures; schema/unknown-component failures also use fixed codes.
No raw prompt, validation input, source content or response is included in errors.

Successful results include seven kinds of advisory warnings:

| Code | Heuristic |
| --- | --- |
| `crowded_layout` | Large cumulative box area or many simultaneous elements |
| `possible_text_collision` | Overlapping estimated label/panel bounds |
| `excessive_elements` | More than eight elements in a scene |
| `sparse_beat` | No active diagram, or only animated text |
| `repetitive_layout` | Identical component/box layouts in at least three scenes |
| `unsupported_visual_requirement` | Unsupported camera/morph/transition/asset intent |
| `new_factual_claim_review` | Visible vocabulary outside narration/claims, or an unlabeled graph |

These are cheap review aids, not objective quality verdicts. Text bounds are coarse,
intentional overlays can warn, and lexical comparisons miss semantic errors and
produce false positives. Component coverage does not prove storyboard intent was
satisfied. Valid JSON, known claim IDs and matching timing cannot prove that a
diagram is accurate or readable. The result stays `pending`, `not_fact_checked`
and `not_authorized`. A human must inspect motion, captions, scientific meaning,
licensing, labels and final video before publication.

## Capacity and spending

Live generation is explicitly selected with `--provider openai --live`. The model
defaults to configurable `gpt-6.1-terra`; unknown pricing or unsupported settings
fail through the existing adapter. Output is bounded at **8,192 tokens**, with
**one attempted call per execution, zero retries**, the unchanged **$5 monthly**
and **$0.50 operation** allowances. The execution UUID is the budget workflow UUID.
The existing ledger is authoritative; this module calculates no separate billing.
Failed/uncertain reservations are never reset. Repeating a saved attempt requires
`--allow-another`, a new execution identity and a new reservation.

Plan uses the provider's conservative UTF-8 byte input estimator, including schema,
instructions and overhead. Output sizing estimates serialized required components
plus an envelope at two bytes/token and doubles that for supporting elements. This
is a capacity heuristic, not tokenizer measurement or vendor-side spending control.

| Synthetic probe | Input estimate | Creative output estimate | Output cap | Estimated maximum cost | Decision |
| --- | ---: | ---: | ---: | ---: | --- |
| One 12-second scene | 41,308 | 2,948 | 8,192 | $0.082268 | One bounded attempt fits |
| Six scenes, 72 seconds | 51,178 | 14,688 | 8,192 | $0.092138 | Live attempt blocked |

Costs reuse the existing configured $1/M input and $5/M output pricing record,
verified 2026-12-11; they reserve the full output cap, not predicted output.
No actual usage/cost is invented for mock responses without usage. Six scenes vary
by content, but this probe exceeds conservative one-request capacity. A future
**separately bounded scene-by-scene approach** is recommended, not implemented in
5.3. Monthly limits are not loosened. Even fitting prompts can produce incomplete
output; no repair loop or retry is introduced.

## Saved artifacts and failure handling

`visual/service.py` saves exclusively beneath ignored
`data/visual-compositions/<project UUID>/<storyboard UUID>/<execution UUID>/`;
synthetic demos use `demos` in place of the project UUID. It writes:

- `request.json`: private validated upstream snapshot, not a public sharing artifact.
- `execution.json`: attempt identity, timestamp, model, output bound, ledger association.
- `composition.json`, `outline.json`: validated composition and authoritative timing.
- `renderer-input.json`: `{composition, outline, showGuides, showTimeline}` props for
  the existing generic renderer.
- `result.json`: completion marker written last, with provider/model/request ID,
  actual usage if available, ledger association, validation/warnings, provenance and
  explicit pending review status.
- `failure.json` on generation failure: safe classification/rule codes and observed
  response metadata/usage if available, never its raw content.

Writes are exclusive and never overwrite existing artifacts or media. Loading a
result revalidates it with the original request, outline, identity, spending and
provenance. Partial filesystem writes are inspectable but not resumable or
transactional; missing completion marker means no completed result. Storage failure
never triggers another API call. Unexpected bugs raise a safe execution error with
the original exception available only via private opt-in debug access. Do not log it.
This is local artifact storage, not new workspace schema or checkpoint recovery.

## Commands and renderer preview

Run Python commands from the repository root:

```sh
.venv/bin/python -m scripts.visual_composition plan --example lidar-synthetic
.venv/bin/python -m scripts.visual_composition plan --example lidar-synthetic --scenes 6
.venv/bin/python -m scripts.visual_composition demo
.venv/bin/python -m scripts.visual_composition demo --scenes 6
.venv/bin/python -m scripts.visual_composition show --file "$RESULT/result.json"
```

Set `RESULT` to the execution directory printed by demo. The synthetic demo actually
calls StoryboardAgent with a mock response, then passes its result to the new agent.
The composition reuses the validated LiDAR development example. Fictional script,
research, approval and narration metadata exist only to test the handoff; no audio
was generated/measured and no genuine LiDAR production script was created. Six-scene
demo repeats this fixture to exercise coverage/capacity, not storytelling quality.
All preview frames remain marked synthetic and unsuitable for publication.

To render that saved input through the existing generic adapters:

```sh
export PATH="/opt/homebrew/opt/node@22/bin:/opt/homebrew/bin:$PATH"
cd renderer
./node_modules/.bin/remotion render src/index.ts Visual-composition \
  "$RESULT/preview.mp4" --props="$RESULT/renderer-input.json"
```

Use an **absolute** `RESULT` path before changing directories. This renders only a
new synthetic, silent preview. It never prepares/replaces pilot media. The new
`Visual-composition` entry uses the existing view and derives duration solely from
the validated outline. TypeScript tests consume actual Python CLI exports for both
one and six scenes and run the matching validator and adapters.

For real saved inputs, plan validates the workspace, approval and narration:

```sh
.venv/bin/python -m scripts.visual_composition plan --storyboard-file "$STORYBOARD"
# Still dry-run, with no client/key reads, writes, reservations or API calls:
.venv/bin/python -m scripts.visual_composition generate --storyboard-file "$STORYBOARD"
# Owner-only future execution, billable, not run during development:
.venv/bin/python -m scripts.visual_composition generate --storyboard-file "$STORYBOARD" \
  --provider openai --model gpt-6.1-terra --live
```

Global options `--data-dir`, `--workspace`, `--ledger` precede the subcommand. Live
generation rejects synthetic/simulated/unknown upstream provenance, fake narration,
oversized plans and shared workspace/ledger paths before reading a key. Real
credentials use the existing secure environment setup in [OPENAI_PROVIDER.md](OPENAI_PROVIDER.md).
No live schema acceptance, visual quality or six-scene live generation is claimed.

## Phase 5.3 verification

- 462 Python tests pass (428 baseline + 34); warnings treated as errors.
- 148 renderer tests pass (143 baseline + 5), including exact Python CLI exports.
- TypeScript typecheck passes; generated contract/schema/catalog files are current.
- All six environment checks pass using Python 3.12.16 and Node 22.24.0.
- A new synthetic preview rendered successfully: H.264, 1080 × 1920, 30 FPS,
  360 frames, 12.000 seconds, silent. Four representative frames were inspected;
  development notices and illustrative labels remain visible, caption area clear.
- No dependency/lockfile changes, paid requests or production media changes.
