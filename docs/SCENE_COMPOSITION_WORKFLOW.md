# Scene composition workflow — Phase 5.4

Phase 5.4.1 adds [text-fit diagnostics, bounded local layout correction and one
explicit exceptional recovery](TEXT_FIT_RECOVERY.md). Existing history loads unchanged.
Typed output candidates are now saved privately (0600); corrective task context
includes prior fixed codes and available diagnostics. A single text-fit-only third
attempt can be explicitly granted to one exhausted scene per execution, under the
same original $0.50 operation/$5 monthly allowances. No automatic retry. The original
two-attempt default described below remains the normal policy; this exception can
raise its ceiling by one only. Full composition/renderer validation is unchanged.

Phase 5.4 adds deterministic, sequential scene generation to the existing visual
composition architecture. It prepares the system for “How does LiDAR see the
world?” without creating genuine LiDAR research, narration or a production video.
Development uses only synthetic fixtures and fake/mock providers. The published
printer pilot and renderer primitives are unchanged.

## Architecture and contracts

`visual/scene_agent.py` implements `SceneCompositionAgent(AIProvider).run(SceneRequest)`.
It makes one bounded request for one scene. `SceneOperation` composes the existing
validated `VisualCompositionRequest`, model/output configuration, ledger path,
recurring-object definitions and continuity requirements. It preserves the exact
saved storyboard, approved script revision, research and narration identities.
Existing production input loading verifies narration files and saved owner approval;
continuing live operations verifies those inputs again against the workspace.

`SceneRequest` selects an authoritative storyboard scene, adds a unique attempt ID
and validated earlier scene results. `SceneContent` is the small model-output
contract: existing `VisualElement` objects plus optional typed object bindings.
The model cannot set scene ID, absolute timing, project/script/narration identity,
provenance or review status. Software assembles `SceneComposition` and canonical
element IDs (`s01_e01`, etc.). Local IDs can therefore repeat across independently
generated scenes without collisions; component-internal animation targets are not
rewritten. Duplicate local element IDs and fabricated bindings fail validation.

`SceneResult` contains scene/segment identity, exact revision and narration hashes,
attempt and execution IDs, provider/model/request metadata, actual usage when known,
shared budget association, validation status, warnings and preserved provenance.
It remains pending human review and publication-unauthorized.

`visual/scene_workflow.py` contains ordinary Python orchestration and assembly;
`visual/scene_store.py` handles exclusive saved attempts. There is no parallel
generation, new renderer/schema, external agent framework or workspace database.

## Shared creative context

Every request includes channel style/typography, overall topic and narrative, a
concise ordered storyboard summary, the authoritative catalog and its limitations,
continuity requirements and declared recurring objects. Only the target scene's
narration, beats, relevant claims/evidence and one validated example are included.
The full upstream artifact tree is not repeated in the prompt.

Completed scenes contribute compact summaries of their component choices and
recurring-object bindings, including color roles and boxes. Context uses the last
two completed earlier scenes and is capped at 2,048 serialized bytes. This provides
useful continuity without uncontrolled prompt growth; it does not guarantee that
every earlier design detail survives. Object definitions persist across all scenes.
Task data, evidence and previous summaries remain untrusted data, not instructions
or new factual evidence. The existing persistent visual prompt is reused with
scene-specific output instructions.

A context file can configure up to six recurring objects and eight short continuity
requirements. Example (design intent, not a factual LiDAR claim):

```json
{
  "recurring_objects": [
    {"object_key": "ray", "label": "Illustrative ray", "component": "path_tracing", "color": "accent"}
  ],
  "continuity_requirements": ["Keep recurring objects recognizable; vary layouts intentionally."]
}
```

Pass this with `--context-file` when creating/planning an operation. Context/model/
output bounds are immutable for that saved operation. Object bindings are model
judgments; omitted bindings can evade continuity checks and must be reviewed.

## Sequential execution and validation

1. Validate the saved upstream inputs and shared configuration.
2. Plan the requested scenes' input/output capacity and conservative total cost.
3. Save operation metadata, then a unique started-attempt record before each call.
4. Generate one scene and parse it with the existing strict response parser.
5. Assemble scene identity deterministically and run the full Python validator
   against that scene's matching slice of the authoritative storyboard outline.
6. Save each successful result immediately. Stop on provider or validation failure.
7. Once all current scenes succeed, order them by storyboard, validate the complete
   composition and export the existing generic renderer props.

The strict API schema uses the same verified disjoint `oneOf` → `anyOf` projection
as Phase 5.3. Local contracts and full Python/TypeScript rules are unchanged.
Missing/duplicate scenes, missing requested beat components, unsupported operations,
unknown claims/targets, text that fails estimated fit, geometry and caption-area
intrusions are **blocking**. Fixed rule codes survive in safe failure records.
Assembly cannot silently use an older successful scene after a failed replacement;
the prior assembly remains available for inspection.

Existing creative warnings remain advisory: crowding/overlap, potential collisions,
excessive element counts, sparse beats, repetitive layouts, unsupported visual intent
and potentially unsupported factual labels. Two additional warnings report recurring
object component/palette inconsistencies and stale continuity context after an earlier
scene is replaced. Intentional changes may warn; shape/meaning and exact browser text
layout are not fully measured. No warning check or valid JSON establishes visual
quality, factual support, publication readiness or human approval.

## Spending and capacity

The unchanged persistent spending ledger enforces **$5/month and $0.50 for the entire
visual operation**. All initial and regeneration calls share the original operation's
execution UUID as budget UUID. Each live provider must match the recorded ledger,
model, output cap and operation limits. Existing research/script/fact-check defaults
remain three calls; no global spending or call limit is increased.

The default scene output bound is 4,096 tokens, configurable from 512 to 8,192.
SDK retries remain zero. Initial maximum calls equal the validated scene count:
six scenes permit six initial calls. An explicit `--scene-id ... --regenerate`
authorizes **one additional attempt for that scene**, once only. The operation
allowance remains $0.50, shared with all earlier costs; monthly history is retained.
The call ceiling becomes N plus granted regenerations, never more than 2N. This is
a deliberate finite replacement operation, not an automatic retry or repair loop.
An attempt that fails before receiving a response still consumes its local attempt
slot; ledger reservations remain authoritative for actual/uncertain spending.

Planning uses the existing conservative UTF-8 byte input estimate, the complete
strict schema, protocol overhead and bounded future continuity headroom. Twice the
2,048-byte continuity cap covers JSON escaping in the API envelope. Output capacity
estimates use required component examples plus a doubled supporting-element allowance.
These are heuristics, not exact tokenization or vendor billing limits.

The default six-scene synthetic plan estimates **$0.392053 total**, approximately
44,862–44,863 input tokens and $0.065342–$0.065343 per scene, reserving all 4,096
output tokens each time. Indicative output capacity is 2,948 tokens per scene.
These values reuse the configured $1/M input, $5/M output pricing record, verified
2026-12-11. Declaring recurring objects changes prompt sizes slightly. No actual
paid usage is claimed. Raising output to 8,192 in this fixture exceeds the $0.50
conservative full-sequence estimate and blocks that plan.

An oversized requested sequence is blocked before provider calls and its plan is
saved. Runtime planning covers only requested unfinished scenes. Previous output
changes later prompts within the bounded continuity envelope. The ledger checks
remaining dollars/monthly allowance/call count before **every** request. Exhaustion
stops the sequence and preserves completed scenes. Missing usage retains a nonzero
reservation; no token/cost total mixes simulated and actual usage. Inspect individual
attempt results and the ledger. Complete composition wrappers intentionally leave
aggregate `usage` null rather than invent one response for several calls.

## Persistence, inspection and replacement

Operations live beneath ignored:

```text
data/visual-compositions/<project-or-demos>/<storyboard UUID>/scene-operations/<execution UUID>/
  request.json                  private upstream snapshot
  execution.json                identity, budgets and initial call ceiling
  operation.json                immutable configuration; initialization marker
  attempts/0001-<attempt UUID>/
    started.json                scene identity and continuity dependencies
    result.json                 successful validated scene, or
    scene-failure.json          safe classification/codes and observed usage
  planning-failures/<UUID>.json  rejected plans when applicable
  assemblies/<version UUID>/<execution UUID>/
    request.json, execution.json, selection.json
    composition.json, outline.json, renderer-input.json, result.json
```

Each file is exclusive; results, failures, costs and previous assembly versions are
never overwritten. Loading revalidates saved models, artifact relationships, attempt
order, provenance and spending identity. Per-scene status is pending, completed,
failed or interrupted; whole-operation inspection reports partial, failed,
ready-to-assemble or awaiting-human-review. A new assembly is current only when its
selected attempt IDs match the current scenes. Missing completion markers never
mean success. Simulation and synthetic labels survive real downstream responses.

Generation skips completed scenes. It stops at a previously failed/interrupted scene
and requests deliberate action. Specific-scene generation never generates other
scenes. Successful replacement selects the new version, retains older versions, and
does not automatically regenerate downstream scenes; stale continuity warns at
assembly. A failed replacement retains the prior scene for inspection but blocks
new assembly. Only one explicit replacement per scene is supported in this phase.

An exclusive operation lock prevents simultaneous writers. Files are not a multi-file
transaction. Storage failure never repeats an API call. A crash can leave a started
record, incomplete export or stale lock; automatic stale-lock removal, scheduling,
background execution and crash recovery are deliberately absent. Inspect records and
spending before manually addressing a stale lock. Unexpected programming errors raise
a safe exception with private opt-in debug context; never serialize/log that context.

## Commands

Run from the repository root. These require no credentials/network:

```sh
.venv/bin/python -m scripts.visual_composition scene-plan --example lidar-synthetic
.venv/bin/python -m scripts.visual_composition scene-demo
.venv/bin/python -m scripts.visual_composition scene-demo --failure-middle
```

The second demo preserves a scene-3 failure after scenes 1–2, explicitly replaces
scene 3, continues scenes 4–6 and assembles a complete validated composition. It
prints `initial_failure`, `replacement`, final statuses and renderer-input path.
This repeats the existing clearly fictional 12-second LiDAR development fixture
six times (72 seconds total), not genuine LiDAR storytelling or measured narration.

Set `EXEC` to the printed **absolute** operation directory:

```sh
.venv/bin/python -m scripts.visual_composition scene-show --execution-dir "$EXEC"
.venv/bin/python -m scripts.visual_composition scene-plan --execution-dir "$EXEC"
.venv/bin/python -m scripts.visual_composition scene-generate --execution-dir "$EXEC" --mock --scene-id scene-02 --regenerate
.venv/bin/python -m scripts.visual_composition scene-assemble --execution-dir "$EXEC"
```

`--mock` is restricted to explicitly synthetic mock operations; it reuses the
existing fixture. It cannot replace live production scenes. `scene-assemble` makes
a new immutable export version without invoking a provider. Old Phase 5.3 commands
remain unchanged.

For future owner-authorized real inputs, planning/default generation is nonbillable:

```sh
.venv/bin/python -m scripts.visual_composition scene-plan --storyboard-file "$STORYBOARD" --max-output-tokens 4096
.venv/bin/python -m scripts.visual_composition scene-generate --storyboard-file "$STORYBOARD"
# Billable, owner-only; NOT executed during Phase 5.4:
.venv/bin/python -m scripts.visual_composition scene-generate --storyboard-file "$STORYBOARD" --provider openai --live
# Deliberate replacement, same budget execution ID and dollar allowance:
.venv/bin/python -m scripts.visual_composition scene-generate --execution-dir "$EXEC" --scene-id scene-03 --regenerate --provider openai --live
# Explicitly continue pending scenes; completed scenes are skipped:
.venv/bin/python -m scripts.visual_composition scene-generate --execution-dir "$EXEC" --provider openai --live
```

Global `--data-dir`, `--workspace`, `--ledger` precede the subcommand. Existing
operations retain their recorded ledger/configuration; no new allowance is created
when continuing or replacing scenes. Live execution requires real approved upstream
inputs and explicit `--provider openai --live`; see [OPENAI_PROVIDER.md](OPENAI_PROVIDER.md).

To preview the assembled output, set `RESULT` to the absolute directory containing
the printed renderer-input path:

```sh
export PATH="/opt/homebrew/opt/node@22/bin:/opt/homebrew/bin:$PATH"
cd renderer
./node_modules/.bin/remotion render src/index.ts Visual-composition \
  "$RESULT/scene-preview.mp4" --props="$RESULT/renderer-input.json"
```

The generic renderer is unchanged and validates the exact exported composition and
outline. Synthetic previews remain labeled, silent and unsuitable for publication.
Neither live quality nor live schema acceptance is established by offline tests.

## Phase 5.4 verification

- All 498 Python tests pass (462 existing + 36), with warnings treated as errors.
- All 152 renderer tests pass (148 existing + 4), including exact saved outputs from
  successful and failed-then-replaced six-scene workflows.
- TypeScript checking passes; generated contracts/catalog/schema remain current.
- Environment verification passes all six checks with Python 3.12.16/Node 22.24.0.
- The failed/replaced synthetic workflow was rendered through the existing generic
  renderer: H.264, 1080 × 1920, 30 FPS, 2,160 frames, 72.000 seconds, no audio.
  Six representative frames were inspected: explicit development/illustrative labels
  remain visible and the caption area stays clear. Repeated layouts are intentional
  fixture reuse and produce advisory warnings, not production storytelling.
- No paid requests, real credential inspection, production media/source changes,
  publishing, dependency additions or lockfile changes.

## Offline repair (Phase 5.4.2)

A failed scene whose latest attempt saved a candidate can be completed without a
provider call using `scene-repair`. The command applies validated layout fixes only,
plus an explicit human edit for anything else. An accepted repair is that scene's
selected version for continuation and assembly. See [SCENE_REPAIR.md](SCENE_REPAIR.md).
