# Phase 5.4.2 — Validated offline scene candidate repair

An explicitly invoked, offline way to finish a scene whose saved, schema-valid
candidate failed validation, without spending a provider call. It is generic, not
LiDAR-specific. The unchanged Python validator decides acceptance; the renderer's
TypeScript validator reaches the same verdict on the shared corpus.

## What failed in the live LiDAR execution

Execution `fa9845c8-18e8-4a5f-b0a7-2aa5a31327d0` (project `5055c238-…`, storyboard
`f198e721-…`) has Scenes 01–04 completed, Scene 05 failed on attempt
`0007-b1f786e0-…` and Scene 06 pending. The saved candidate has 12 elements. Revalidating
it locally reports exactly four issues:

| Issue | Path | Cause |
| --- | --- | --- |
| `text_does_not_fit` | `s05_e01` `component.text` | "Different directions" at heading 84 px needs 914 px for one line; the box is 880 px wide, so it wraps to two lines (186.48 px) in a 110 px box |
| `text_does_not_fit` | `s05_e10` `parts.1.label` | "Mirror 1" needs 44 px × 8 × 0.56 + 48 = 245.12 px; the part is 0.23 × 900 = 207 px |
| `text_does_not_fit` | `s05_e10` `parts.2.label` | "Mirror 2", same measurement |
| `beat_component_missing` | `scenes.0` | **`scene-05-beat-05` needs an `animated_text` element animated in it** |

Beat 05 (135 frames, claim `6b9dc749-…`) asks for this: "Keep the two-mirror
schematic visible but muted while a concise qualification appears above it." Its
storyboard on-screen text is "One device's design" and "Not every LiDAR". None of the
candidate's three text elements has a step in beat 05, and no qualification text exists.

**Why local text fitting did not run.** The Phase 5.4.1 pass (`text-fit-v1`) adjusts
layout only when text is the only failure, which is `report.codes ==
["text_does_not_fit"]`. The coverage violation blocked it entirely: zero layout
adjustments were recorded. Even without that block, `text-fit-v1` refuses to widen
the mirror nodes. The beam (`s05_e11`) is a `path_tracing` overlay drawn in the
**same box** as the diagram, and any growth "into" a visible element is rejected.

## The offline repair workflow

```sh
# Dry run (default): no writes, no provider, no credentials, no ledger access
.venv/bin/python -m scripts.visual_composition scene-repair --execution-dir "$EXEC" --scene-id scene-05
# Save a versioned, unaccepted repair (for review or as a starting point for edits)
… scene-repair --execution-dir "$EXEC" --scene-id scene-05 --save
# Use an explicit human-edited candidate; accept only if fully valid
… scene-repair --execution-dir "$EXEC" --scene-id scene-05 --candidate-file EDIT.json --accept
```

1. **Source.** Only the scene's **latest** attempt can be repaired, and only if it
   failed and has a saved `candidate.json`. Completed scenes, scenes that were never
   attempted, legacy failures without a candidate, and an attempt that already has
   an accepted repair are refused.
2. **Candidate.** By default the source candidate is used. Alternatively,
   `--candidate-file` takes a human-edited `{elements, object_bindings}` file (or a
   saved candidate wrapper of the same execution). It must pass the normal
   `SceneContent` schema (at most 12 elements). Local IDs are namespaced exactly as
   generation does.
3. **Deterministic layout.** `fit_composition(…, policy="offline-repair-v1")` runs the
   same finite, wording-preserving variants as 5.4.1, with two differences:
   - It may reduce text failures while other violations exist. Each accepted
     variant must strictly reduce text issues, and the set of non-text issues must
     not grow. Nothing else is repaired or hidden.
   - A **centred** node widening may ignore an overlay drawn in the identical box.
     Unit-space geometry, such as a beam through part centres, stays aligned
     because the centre does not move.

   `text-fit-v1` (the generation path) is unchanged.
4. **Requirements.** Anything still failing is reported as a typed
   `RepairRequirement`. For coverage this includes the beat ID, required component,
   duration, the storyboard's own on-screen text, visual description, motion and
   claim IDs, the element count against the 12-element limit, and the reason.
   **Coverage is never repaired automatically.** Choosing wording, placement and
   emphasis is editorial, and inventing text or visual concepts is out of scope.
5. **Review signals.** For human edits, the report lists elements that were added,
   removed or modified. It also flags every new viewer-visible string, either
   `new_text_from_storyboard:…` or `new_text_requires_fact_review:…`.
6. **Saving.** `--save` and `--accept` stage a directory and rename it into
   `repairs/{sequence:04d}-{repair_id}/`. The directory holds:
   - `candidate.json`: the repaired content, mode 0600.
   - `human-edit-input.json`: the exact input bytes, 0600, for human edits only.
   - `repair.json`: a `SceneRepairRecord` with:
     - the source attempt ID;
     - SHA-256 digests of the source candidate and the repaired candidate;
     - before/after codes and layout adjustments;
     - the content change history, requirements and review warnings;
     - status and `provider_calls: 0`.
   - `result.json`: only when accepted.

   Repairs are append-only versions. Original attempts are never modified. Every
   load re-checks both digests, so tampering with either candidate makes the store
   refuse to load.
7. **Acceptance.** `--accept` writes nothing unless the full scene validator passes
   and the bindings are valid (exit code 1 otherwise). The accepted result is an
   ordinary `SceneResult` that passes `validate_scene_result`. Its `attempt_id` is
   the repair ID. `repaired_from_attempt_id` and `repair_method` (`offline_layout` |
   `human_edit`) record its origin. `provider`/`model`/`request_id` describe the
   source response, and `usage` is `null`, so the source attempt's tokens are never
   counted twice. Human review stays pending and publication stays unauthorised.
8. **Selection and continuation.** An accepted repair completes its failed source
   attempt. `selected()`, `latest()`, `run_scenes`, assembly, continuity summaries
   and assembly-selection validation all treat it as that scene's version.
   A later explicit regeneration supersedes it, and a failed regeneration never
   falls back to it. Repairs add no attempt, ledger row, reservation or call grant.
   `maximum_attempted_calls`, the eight-call ceiling and the $0.50/$5 limits are
   untouched.

## Dry-run report for the real Scene 05

Command 1 above, run on the real execution, produced this report. Every execution
file and the spending database were byte-identical before and after.

- `before`: `beat_component_missing`, `text_does_not_fit` (four issues above).
- `layout_adjustments`:
  - `s05_e01` `text_style` heading → body. 56 px fits one line in the unchanged
    880 × 110 box.
  - `s05_e10` parts 1 and 2 widened from 0.23 to 0.2822, centred. Their x positions
    are now 0.3339 and 0.6339, and the beam still passes through both centres.
- `after`: `beat_component_missing` only: `scene-05-beat-05` / `animated_text`, 12 of
  12 elements used, so a human edit must also remove or consolidate an element.
- `status: requires_human_edit`, `provider_calls: 0`.
- Accounting: 7 recorded attempts, ceiling 8, 1 remaining, pending `scene-06`.

## Proposed human edit (requires the owner's review)

`data/repair-drafts/scene-05-human-edit.json` (ignored, 0600) is a **proposal**,
not an automatic repair. It makes one editorial trade:

- **Removes** the three 8 px endpoint markers (`endpoint_upper/middle/lower`) of the
  beat 01 ray fan. The rays still trace in sequence; only the brief endpoint
  emphasis is lost.
- **Adds** the storyboard's own beat 05 wording verbatim, as two `animated_text`
  elements linked to claim `6b9dc749-…`:
  - "One device's design": body, box 118, 990, 844 × 100, enter 0.05–0.35.
  - "Not every LiDAR": heading, box 100, 1110, 880 × 130, emphasis on "every",
    enter 0.30–0.60.

  These sit below the schematic because the space above it already holds "One
  Blickfeld device" and the illustrative label.
- **Leaves everything else unchanged**, including timing, claims, the other text, the
  diagram and the beam.

Its dry run reports `validated`, with no requirements and both layout adjustments
above. The review warnings say both new strings come from the storyboard. Catalog
v1 has no "dim" operation, so the storyboard's "muted schematic" cannot be
expressed. Note this in human review; the validator does not require it.
Reasonable alternatives, such as keeping the markers and showing only one
qualification line, are the owner's call. Edit the draft, rerun the dry run, then
accept.

## Accepting Scene 05 and continuing Scene 06

```sh
EXEC="data/visual-compositions/5055c238-e328-4107-9231-14505531563b/f198e721-3080-4e1b-b51a-773b86bec9d6/scene-operations/fa9845c8-18e8-4a5f-b0a7-2aa5a31327d0"

# Offline, no provider call. Not executed during development:
.venv/bin/python -m scripts.visual_composition scene-repair \
  --execution-dir "$EXEC" --scene-id scene-05 \
  --candidate-file data/repair-drafts/scene-05-human-edit.json --accept

# Offline plan: should now list only scene-06 (estimated maximum $0.077011):
.venv/bin/python -m scripts.visual_composition scene-generate --execution-dir "$EXEC"

# OWNER-ONLY, billable, one call: generates Scene 06, then assembles. Not executed:
.venv/bin/python -m scripts.visual_composition scene-generate \
  --execution-dir "$EXEC" --provider openai --live
```

**Can Scene 06 continue under the eight-call ceiling?** Yes, with exactly one call
and no margin:

- **Calls.** The ceiling is 6 scenes + 1 regeneration + 1 text-fit recovery = 8.
  Seven attempts have been recorded, and the repair adds none, so Scene 06 is the
  8th and final call.
- **Dollars.** Usage recorded in the attempt files totals about $0.114 at the
  pinned pricing. Scene 06's worst-case estimate is $0.077, about $0.19 combined
  against the $0.50 operation allowance and the $5 monthly limit. The ledger, not
  this estimate, is authoritative and is checked before the call.
- **No fallback within eight calls.** If Scene 06 fails, no call remains. It would
  not be eligible for text-fit recovery, which needs two text-only failures and was
  already used by Scene 02. Under the existing policy, an explicit regeneration
  would raise the ceiling to 9 (scenes + regenerations), so it needs the owner's
  decision to go beyond eight calls. Scene 05 could have been regenerated the same
  way, and offline repair avoids exactly that. The option that costs no call is
  another offline repair of Scene 06's saved candidate.
  Continuity: Scene 06's request will summarise the repaired Scene 05 as untrusted
  creative context.

## Verification

- 13 new Python tests in `tests/test_scene_repair.py`. They use a synthetic
  reproduction of the actual pattern (uncovered beat, oversized heading, narrow node
  label under a co-registered overlay) and cover:
  - the dry run writing nothing;
  - `text-fit-v1` staying unchanged;
  - refused incomplete acceptance;
  - versioned 0600 saves;
  - human-edit acceptance and continuation;
  - fact-review flags;
  - unsafe edits;
  - tampering;
  - supersession by regeneration;
  - a fake-SDK live run that reproduces 7 calls, repairs Scene 05 with the ledger
    bytes unchanged, and completes Scene 06 as the 8th ledger row.
- `contracts/visual/fixtures/scene-repair-cases.json` reproduces the real Scene 05
  geometry (12 elements) with generic wording. It runs in Python and in
  `renderer/tests/sceneRepair.test.ts`, which must report identical codes for the
  failed, partially repaired, human-edited and accepted stages. Python also checks
  that its deterministic repair reproduces the corpus exactly.
