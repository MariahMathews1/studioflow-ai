# Phase 5.4.1 — text-fitting reliability and LiDAR recovery preparation

## Findings from the actual saved execution

- Project: `5055c238-e328-4107-9231-14505531563b`.
- Storyboard: `f198e721-3080-4e1b-b51a-773b86bec9d6`.
- Execution/budget UUID: `fa9845c8-18e8-4a5f-b0a7-2aa5a31327d0`.
- Scene 01 succeeded. Scene 02's initial and replacement attempts both saved only
  `InvalidResponseError` / `text_does_not_fit`, provider/request metadata and usage.
  Scenes 03–06 are pending. Neither failed generation's configuration or raw response
  was saved. Request IDs and token counts cannot reconstruct those configurations.

**Local recovery of this Scene 02 is impossible from the available artifacts.**
No failing element, exact label or box can be identified retrospectively. Its
storyboard requests a technical diagram and moving objects, with one planned
27-character on-screen string, but that does not prove how either model response
placed the string. Do not attribute the failure to an invented element.

The evidence supports a reliability/diagnostic gap: schema character limits and
component minimum dimensions are independent of text-fit rules. The previous prompt
included raw metrics but did not explain their practical relationships. Examples:

- `animated_text` defaults to **104 px**, not 56 px. Even a one-line headline needs
  109.2 px height before breathing room. A 90 px tall box cannot hold it at display
  style. Words wrap naturally, at most three lines; a long unbreakable word may be
  impossible even at body style within the 936 px safe width.
- Diagram part labels are **44 px, single line**. A six-character label needs
  `6 × 44 × .56 + 48 = 195.84 px`; a node occupying 10% of an 888 px panel is only
  88.8 px wide. Schema-valid label and rectangle values do not imply fit.
- Flow stages use **52 px**. Horizontal layouts divide width after 64 px gaps, so
  even short schema-valid labels can overflow. Vertical layouts often provide space.
- Grid/callout labels use 44 px plus 54 px padding and a 600 px cap: at most **22
  characters**, despite the label schema allowing 32. A longer headline belongs in
  supported animated text, not an overlong callout.
- Code defaults to 68 px, has token/panel padding and never wraps; its supported
  minimum is 44 px. No font or character limit was weakened.

Python and TypeScript use the same existing rules. No disagreement was found or
validator change introduced. Exact browser glyph/animation bounds remain estimates.

## Diagnostics and guidance

`visual/text_fit.py` derives typed diagnostics from the full validation report:
scene ID, canonical element ID/index, component type, property path, character count,
box dimensions, effective available width/height, font style/size and estimated
required dimensions. It includes **no label wording, raw prompt, raw response,
credential, private SDK exception or arbitrary validation message**.

The fixed rule code remains `text_does_not_fit`. Agent errors preserve it; new
`scene-failure.json`/single-request failure files also retain diagnostics and local
adjustment records. Older files load with empty diagnostic defaults, honestly.

The authoritative catalog now has compact `text_fitting` guidance: formulas,
supported styles, safe-area bounds, short-label recommendations and configurations
tested against the actual validator. Regenerate it with the existing export command;
do not edit generated JSON. No composition schema, primitive, adapter or capability
changes were necessary.

Explicit regeneration/recovery includes prior rule codes and available diagnostics
as untrusted corrective task data, separate from system instructions. Context is
bounded to 2,048 serialized bytes; planning reserves extra JSON-escaping headroom.
Legacy failures contribute known codes, never invented details.

## Finite deterministic layout pass

Both whole-composition and scene generation use the same local pass. It runs only
when the existing full validator reports **text-fit failures exclusively**. Other
structural errors are not repaired or hidden. At most thirty candidates per element
are considered, with no provider call, recursion or unbounded iteration.

Supported adjustments:

- Animated text: use existing heading/body styles (body minimum 56 px), then try
  bounded box expansion and a few safe positions. The renderer already wraps words;
  no newline insertion, word splitting, truncation or rewriting occurs.
- Code: try supported 56/44 px sizes; preserve every token, caption and line.
- Flow: try horizontal-to-vertical layout inside its existing box if clear.
- Diagram node labels: enlarge a generic node inside its panel when unobstructed;
  preserve parts/links/labels and never reshape motors/scientific drawings.

New expanded/moved boxes must stay in the content safe area and clear of co-visible
artwork, including conservative external-label footprints and a gutter. Diagram
nodes cannot grow over sibling parts or callouts. Typography changes inside an
unchanged box do not enlarge its occupied box. Caption intrusion is never ignored.
Fixed labels are never shrunk below their renderer font. Long unbreakable text,
fixed-width callouts or crowded diagrams can remain unrepairable.

Every accepted candidate must strictly reduce text failures, introduce no other
rule failures and pass a complete scene/composition recheck. Each property adjustment
records scene/element, before/after geometry/style and reason, without text content.
Failed scenes retain their failure; no invalid configuration becomes renderer input.
Success still requires human creative/factual review and is not publication approval.

New schema-valid model configurations are saved privately as `candidate.json`,
exclusive with mode **0600**, alongside attempt metadata. These contain typed output
and response metadata, never an entire prompt or raw response envelope. This avoids
losing future diagnostic material; it does not manufacture old missing responses or
implement general crash recovery. Public diagnostics omit candidate wording.

## One exceptional recovery attempt, same original budget

Normal policy remains initial attempt plus one explicit replacement per scene.
`--recover-text-fit` permits **one additional attempt for one scene per execution**
only when exactly two prior attempts failed with InvalidResponseError and exclusively
`text_does_not_fit`, with no successful scene version. It requires the existing
execution directory and exact scene ID. The grant records both failed attempt IDs
and policy version before generation in a new, exclusive file; it never edits
original execution metadata, successful scenes, failures or costs.

The default research/script/fact-check three-call policy is unchanged. For this
six-scene operation, the call ceiling is eight: six initial calls, Scene 02's normal
replacement, and this one exception. A fourth Scene 02 attempt is rejected, even
after a provider failure or budget rejection. Ordinary scene replacements retain
their original bounds. SDK retries remain zero; there is no automatic repair call.

All calls use the original budget UUID and ledger. Limits remain **$0.50 total
operation / $5 monthly**, including prior actual/uncertain costs. The ledger checks
each request; local layout work makes no new reservation and never settles usage
again. Tests use fake clients and temporary ledgers to verify old rows are preserved,
uncertain reservations stay encumbered and insufficient funds block the extra call.

Read-only inspection found three settled operation records, locally accounted at
**$0.043954** in total. The corrected Scene 02 conservative dry-run estimate is
**$0.074982**, with a 4,096 output-token bound. Estimates are not invoices/vendor-side
billing guarantees; later prompts depend on earlier generated content and the ledger
must still check the monthly balance. No paid request was executed in this phase.

The dry-run for all unfinished Scenes 02–06 fits the capacity checks and estimates
**$0.376434 additional** including the recovery. Adding the existing locally
accounted amount gives **$0.420388** of estimated total operation exposure, within
$0.50. These are conservative plans; per-request checks remain mandatory.

## Exact recovery and continuation commands

From the repository root:

```sh
EXEC="data/visual-compositions/5055c238-e328-4107-9231-14505531563b/f198e721-3080-4e1b-b51a-773b86bec9d6/scene-operations/fa9845c8-18e8-4a5f-b0a7-2aa5a31327d0"

# Executed: eligible, no saved candidate, same IDs, $5/$0.50, eight-call ceiling.
# No client, key read, database write, authorization write or reservation:
.venv/bin/python -m scripts.visual_composition scene-generate \
  --execution-dir "$EXEC" --scene-id scene-02 --recover-text-fit

# OWNER-ONLY LATER: one billable recovery attempt. NOT executed here:
.venv/bin/python -m scripts.visual_composition scene-generate \
  --execution-dir "$EXEC" --scene-id scene-02 --recover-text-fit \
  --provider openai --live

# Inspect before continuing; only proceed if Scene 02 completed:
.venv/bin/python -m scripts.visual_composition scene-show --execution-dir "$EXEC"

# OWNER-ONLY LATER: skips completed Scenes 01–02, generates pending 03–06,
# then assembles with the existing generic renderer export. NOT executed here:
.venv/bin/python -m scripts.visual_composition scene-generate \
  --execution-dir "$EXEC" --provider openai --live
```

Do not restart with `--storyboard-file`, create another execution/budget UUID, reset
the ledger, edit old attempts or regenerate upstream script/narration/captions/
storyboard. All original execution-file and ledger hashes were snapshotted before
development and checked afterward. Preparation leaves the real state at Scene 01
completed, Scene 02 failed twice, Scenes 03–06 pending, awaiting the owner's live call.

## Verification

- **516 Python tests pass** (498 existing + 18), with warnings treated as errors.
- **156 renderer tests pass** (152 existing + 4). The new cases cover headlines,
  diagram nodes, flows and code: original overflows fail in TypeScript, corrected
  configurations pass unchanged rules and draw through the existing adapters.
- TypeScript checking passes and generated contracts/catalog are current.
- All six environment checks pass with Python 3.12.16 and Node 22.24.0.
- Offline fake-client tests exercise a full three-prior-attempt/recovery/continuation
  sequence with eight ledger rows under one UUID, plus rejection when uncertain
  prior spending leaves insufficient funds. No old rows are overwritten.
- All original execution files and the real spending DB are byte-identical to
  pre-development hashes; no fourth attempt, recovery grant or upstream regeneration.
- Recovery plan copy: `data/preparation/text-fit-recovery-plan.json` (ignored).
  No new dependencies, lockfile changes, validator relaxations or pilot changes.

## Phase 5.4.2 follow-up

Scene 05 of this execution later failed with mixed codes (`beat_component_missing`
plus `text_does_not_fit`), so the `text-fit-v1` pass did not run. The offline,
explicitly invoked repair workflow and the Scene 06 continuation are documented in
[SCENE_REPAIR.md](SCENE_REPAIR.md). `text-fit-v1` itself is unchanged.
