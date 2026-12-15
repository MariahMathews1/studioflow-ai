# Creative quality — Phase 5.6B.2

Implemented B4, B5, B8 and B9. These deterministic Python heuristics extend the
local quality report. Findings are advisory editorial questions, not validation
failures, automatic edits, factual verdicts or publication decisions. Historical
productions and storyboard timing are unchanged. B10 policy and Phase 5.6B.3
camera/transitions remain outside this milestone.

## Inputs and timing

`visual/creative_checks.py` consumes validated composition/outline objects and the
matching prepared manifest's caption words and narration windows. The storyboard
remains the only timing authority. Animation fractions are resolved through the
existing beat-window/presence helpers. Reading uses the fully entered interval
before exit starts; words-per-duration also checks the full visible interval.
Text-bearing regions are estimated from supported component geometry. Coarse
unmeasured code/graph text is excluded from reading and matching, not invented.

For pacing, the analyzer matches a complete visible-label token sequence to its
first caption occurrence **within that scene**. Single-token labels shorter than
five characters are skipped. No match means no synchronization verdict. Matching
is case/punctuation insensitive, not semantic: paraphrases, synonyms, conceptual
introductions without matching labels and repeated mentions need human review.
Caption word timing is the proxy for spoken introduction. Recognized matches are
`likely`; any estimated/mixed/unknown word timing makes the match `uncertain`.
No assumption requires every spoken word to animate. Reveals use element entrance
start; internal diagram parts are not individually timed by this heuristic.

Meaningful declared activity includes every non-exit animation step. A parked
scene is considered only after both the last such step and all estimated reading
allowances, while narration still continues. This predicts inactivity from the
composition rather than detecting every visible pixel change. Deliberate held
explanations may be appropriate. Late reveals check reading allowance until the
scene ends; this may overlap a readable-hold finding for the same element.

## Defaults and configuration

Use the existing report command. Add `--creative-thresholds thresholds.json` to
supply any subset of the following flat JSON keys. Unknown keys, nonpositive or
nonfinite values, invalid fractions, and noninteger block counts are refused.
The effective values are written to `creative_diagnostics.thresholds` in the
report. The Python API also accepts a frozen `CreativeThresholds` object.

| Key | Default | Interpretation |
| --- | --- | --- |
| `mention_gap_seconds` | 1.5 | Maximum absolute entrance/first-phrase gap |
| `reading_words_per_second` | 3 | Estimated reading throughput |
| `reading_base_seconds` | 0.5 | Orientation allowance in addition to word time |
| `minimum_hold_seconds` | 1 | Minimum settled reading window |
| `parked_seconds` | 3 | Excess inactivity after reading while narration continues |
| `start_delay_seconds` | 1 | Delay after narration starts before declared activity |
| `max_text_blocks` | 4 | Maximum simultaneous settled text-bearing elements |
| `max_headings` | 1 | Maximum simultaneous display/heading text elements |
| `unused_vertical_fraction` | 0.65 | Unused safe-area height, considered only with excess text blocks |
| `position_change_fraction` | 0.4 | Center displacement as fraction of reference 1060px content height |
| `label_distance_px` | 240 | Short body-text center distance from every co-visible graphic |

For example, `{"mention_gap_seconds": 2, "parked_seconds": 4}` overrides only
two defaults. No defaults were adjusted to target a LiDAR result. These are
project review heuristics, not universal reading-speed or platform requirements.

## Findings

Each consolidated finding includes code, severity, confidence, scene, beat IDs,
element IDs, global frame range, `timestamp_seconds`, reason and suggested
correction. JSON includes informational findings too; Markdown summarizes those.
`summary.actionable_by_source` separates creative checks from historical collision
and rendered-motion findings. Existing report fields and visual contracts remain.

| Codes | Meaning |
| --- | --- |
| `reveal_far_from_mention` | Exact visible phrase appears significantly before/after narration |
| `late_reveal_for_comprehension` | Scene ends before post-entrance reading allowance |
| `delayed_visual_activity`, `parked_scene` | Delayed start or unnecessary predicted inactivity |
| `insufficient_readable_hold`, `too_many_words_for_duration` | Reading allowance exceeds settled/full visible time |
| `excessive_text_blocks`, `competing_headings`, `weak_visual_hierarchy` | Concurrent text density or lack of a clear primary heading |
| `crowded_with_unused_vertical_space` | Excess text blocks clustered vertically while safe height is unused |
| `label_far_from_graphic` | Short body text is distant from co-visible graphics; target unknown |
| `recurring_label_changed`, `recurring_color_changed`, `recurring_identity_changed` | Explicitly bound object changes labels, role fields, component or part identity |
| `recurring_position_changed` | Large center displacement; editorial intent unknown |
| `repeated_recurring_representation`, `contradictory_recurring_representation` | Same explicit object key has overlapping duplicate or differing component representations |
| `ambiguous_recurring_object` | Multiple/missing binding targets; cross-scene comparison skipped |

All new findings have low severity. Reading-hold and explicit identity changes
are `likely`; density, label proximity, position, late comprehension and inactivity
are `uncertain`. Whitespace alone never produces a finding. Text-block counting
is per element, so multiple labels within a diagram share a block but contribute
to its word count. Display/heading roles determine hierarchy; this is not a
perceptual salience model. Center-distance label matching does not infer targets.

## Recurring objects and provenance

When `--visual-result` is supplied for a scene sequence, existing `verify_base`
integrity checks verify its assembly/revision chain and selected scene history.
Only those selected attempts' explicit `object_key`/`element_id` bindings are used.
Review edits preserve bound identities. Missing/multiple targets are advisory
ambiguities, not guessed matches. No labels, spatial similarities, local part IDs
or coincident element IDs alone establish identity between scenes.

Color comparison covers explicit top-level `*color_role` fields; component type
and diagram part IDs/kinds provide the structural identity signature. Shape,
meaning and aesthetic equivalence are not inferred. Position changes are always
uncertain because the existing contract does not encode expected motion across a
cut. Bindings need not occur in adjacent scenes. An unbound production reports
metadata unavailable; that does not certify consistency.

## Scene-agent guidance and compatibility

`scene_agent.py` defaults to original instructions tagged `scene-creative-v2`.
They address one idea at a time, label collisions/proximity, narration alignment,
readable holds, hierarchy, recurring identities, restrained density, useful motion
and vertical safe-area use. Each topic references a diagnostic code. No third-party
skill text is included. Source development skills remain separate from prompts.

`build_scene_request(..., guidance_version="scene-creative-v1")` reconstructs the
pre-B9 scene-specific instructions; unknown versions are refused. Default v2
changes system guidance only, not task/output contracts or identity checks. Old
saved artifacts load unchanged and are not regenerated. Historical attempts have
no guidance-version field; they are not relabelled. Full historical request replay
still requires the historical code/catalog version, not just this selector.
The existing estimator accounts for new prompt bytes before reservations; spending
ceilings, call counts, retries and paid-execution gates remain unchanged.

## Actual LiDAR review (2026-12-15)

New reports are under
`data/renderer/out/productions/5055c238-e328-4107-9231-14505531563b/`:

| Input | Production prefix | Review directory | B.1 actionable | New creative | Total |
| --- | --- | --- | --- | --- | --- |
| Original preview | `1b90c544` | `review/quality-20261215T140335Z` | 6 | 25 | 31 |
| Corrected preview | `4dcb0c42` | `review/quality-20261215T140338Z` | 0 | 27 | 27 |
| Existing master | `4dcb0c42` | `review/quality-20261215T140341Z` | 0 | 27 | 27 |

| New code | Original | Corrected/master |
| --- | --- | --- |
| `reveal_far_from_mention` | 4 | 4 |
| `insufficient_readable_hold` | 4 | 5 |
| `late_reveal_for_comprehension` | 3 | 3 |
| `excessive_text_blocks` | 3 | 3 |
| `competing_headings` | 1 | 1 |
| `weak_visual_hierarchy` | 2 | 2 |
| `label_far_from_graphic` | 8 | 9 |

The corrected revision adds a reading-hold finding for `s04_e09` (0.56s
versus the 1.00s minimum), and a label-proximity finding for `s06_e12`. These
account for the two additional creative findings relative to the original.
They are results of the new checks, not regression verdicts or reasons to
automatically revise either published video.

No parked/delayed-start, word-density or clustered-whitespace findings occur at
these defaults. The corrected preview and master have identical creative findings.
The first four reveal windows are scene 02 at 3.267–7.233s and 5.4–9.9s, scene 05
at 37.267–38.8s and scene 06 at 52.833–54.767s. These label-based estimates need
rendered-frame and narration review, especially with partially estimated captions.
LiDAR has **zero explicit recurring-object bindings**: continuity comparison is
unavailable, not passed. We did not reconstruct missing metadata or modify the
published videos. Full per-element evidence and suggestions are in the reports.
The earlier six-versus-zero result remains valid for B.1 checks alone.

## Regression coverage

Synthetic tests cover early/late/synchronized reveals; no matching phrase;
insufficient/adequate reading time; crowded text, competing headings and hierarchy;
intentional whitespace; disjoint text windows; parked scenes with reading allowance;
stable/changed labels, colors, identity and position; ambiguous/duplicated explicit
bindings; duplicate versus nonoverlapping representations; invalid/configured
thresholds; read-only inputs; and v1/v2 instructions with a mock provider.
An integration test recovers binding metadata from a real temporary mock scene
store/assembly rather than fabricating production metadata. No paid provider or
new production media is involved.

## Final verification

- Full Python suite: **615 passed**, warnings treated as errors (`-W error`),
  121.890 seconds. Fourteen new creative tests; all 601 baseline tests retained.
- Renderer: **171 passed, 1 intentionally skipped**. The ordinary skip is the
  external-validation bridge, exercised successfully by the Python review-edit tests.
- TypeScript typecheck: passed. Generated-contract `--check`: current.
- All three installed development skills: verified against their lock.
- Environment: **6/6 passed** (documented Python 3.12 / Node 22 PATH).
- `git diff --check`: passed; nothing staged or committed by this work.
- **493 pre-existing files** under `data/` and `renderer/public/prepared/` remain
  SHA-256 identical. This includes the 478-file baseline plus the prior follow-up's
  reports/contact sheets. Production attempts, approved revisions, narration,
  captions, previews, both masters and databases remain unchanged.
- Ledger: **17 settled requests, $0.270577, zero unresolved reservations**.

Only new analysis outputs were added under ignored data paths. No paid requests,
credentials, production generation, dependency changes, automatic repair,
publication, camera or transitions were involved. Stop after Phase 5.6B.2.
