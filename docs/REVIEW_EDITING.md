# Phase 5.5C — Versioned visual review and editing

A generic, offline way to correct a **completed** visual composition after a
human has watched its review render. Phase 5.4.2 repair only finishes *failed*
scene attempts. Review editing works on an accepted scene assembly, or on an
earlier review revision, and produces a new production revision. Nothing
historical is rewritten.

No provider is constructed, no credential is read and the spending ledger is
never opened. There is no LiDAR-specific code or React component, and no catalog
component or animation operation was added.

## Pieces

| Piece | File | Role |
| --- | --- | --- |
| Edit contract, apply, verify | `studioflow_ai/visual/review_edit.py` | `studioflow.review-edit.v1` input, append-only `review-revisions/`, re-derivation on every load |
| Command | `scripts/review_edit.py` | `plan` (dry run), `accept`, `approve`, `inspect` |
| TypeScript validation | `renderer/tests/externalValidation.test.ts` | Runs the renderer's own `validateComposition` and `prepareComposition` on the revised composition; skipped in ordinary test runs |
| Production binding | `render/production.py` (`load_visual`) | A revision is a third production kind, `review_revision`, with its own production folder |
| Scene and frame review | `prepare_production frames` | Storyboard-derived frame windows, representative frames and exact Remotion commands; `--render` renders only that window to a new file |

## Edit input

The input is a JSON file that names the exact base by sha256. Every operation
targets one element of one scene and carries a reason, plus an optional review
issue reference:

```json
{"edit_schema": "studioflow.review-edit.v1",
 "base_result_sha256": "<sha256 of the base result.json>",
 "summary": "What this revision fixes",
 "scenes": [{"scene_id": "scene-05", "operations": [
   {"op": "set", "element_id": "s05_e07", "path": "component.parts.2.rect",
    "value": {"x": 0.69, "y": 0.24, "width": 0.2822, "height": 0.2},
    "reason": "Move Mirror 2 clear of the illustrative tag.", "issue": "LIDAR_REVIEW#2"}]}]}
```

The three operations are:

- **`set`** replaces the value at an existing path inside `layer`, `box`,
  `component`, `animations`, `claim_ids` or `illustrative_label`. Edits never
  create new fields, and `element_id` cannot be edited.
- **`add_element`** adds a complete element. Its ID must use the scene's
  namespace (`sNN_eNN`).
- **`remove_element`** removes an element.

### Checks before anything is written

The edit is refused outright (exit code 1, nothing written) for any of these:

- an unknown or foreign element;
- an unknown path or a non-editable field;
- a duplicate ID or an ID mismatch;
- more than 12 elements in a scene;
- a schema error, such as a missing reason;
- a base whose sha256 does not match.

The dry run then reports a **rejected** status for any of these:

- `no_change`: a scene left unchanged by its own operations;
- `claim_removed`: a scene would lose a claim link;
- `illustrative_label_removed`: a scene would lose an illustrative or
  qualification tag;
- `bound_element_removed`: an element bound to a recurring object would be
  removed;
- an unchanged scene that differs from its base;
- a failure in the Python composition validator against the unchanged outline;
- a failure in the renderer's TypeScript validator, or in pre-render preparation.

Every new viewer-visible string is flagged, as `new_text_from_storyboard:…` or
`new_text_requires_fact_review:…`.

Identity, title, composition ID, synthetic flag, notice, catalog version and the
outline (timing) cannot be changed: edits only touch scene elements.

## Revisions

`accept` writes nothing unless the dry run is `validated`. A revision is staged,
then renamed into `<operation>/review-revisions/<seq:04d>-<revision_id>/`. The
folder holds:

- `edit-input.json`: the exact input bytes, mode 0600;
- `revision.json`: a `ReviewRevisionRecord`. It contains:
  - the base kind and relative path, with base result and composition checksums;
  - the edit-input checksum and the summary;
  - for each edited scene, its source and revised checksums, the element
    changes, the issue references and the review warnings;
  - the unchanged scene IDs;
  - the revised composition and outline checksums;
  - `python_validation`/`typescript_validation: passed`, `provider_calls: 0`;
  - `human_visual_review: pending` and `publication_status: not_authorized`.
- `<execution_id>/`: the standard result export (`request.json`,
  `execution.json`, `composition.json`, `outline.json`, `renderer-input.json`,
  `result.json`). Only the composition, `generated_at` and the recomputed
  creative warnings differ from the base. Continuity warnings are carried over.

**Loading re-derives the revision.** On every load it checks:

- that the record matches its folder name and sequence;
- the edit-input digest and the base digest;
- that the base is still intact and current: an assembly must still be the
  current selection of its scene operation, and a revision is verified
  recursively;
- that applying the recorded edits to the base reproduces the stored
  composition exactly;
- that the exports match the stored composition;
- that the composition passes the validator.

Any tampering makes preparation fail.

The base can be an assembly or an earlier revision, so revisions chain. The
scene store is unaware of revisions: the original assembly stays current and
preparable, and every historical production folder and render keeps verifying.

## Production revisions and approval

```sh
OP=data/visual-compositions/<project>/<storyboard>/scene-operations/<execution>
.venv/bin/python -m scripts.review_edit plan   --base-result "$OP/assemblies/<a>/<execution>/result.json" --edits EDIT.json
.venv/bin/python -m scripts.review_edit accept --base-result "$OP/assemblies/<a>/<execution>/result.json" --edits EDIT.json
.venv/bin/python -m scripts.prepare_production <identity flags> --visual-result "$OP/review-revisions/<seq>-<rev>/<execution>/result.json"
.venv/bin/python -m scripts.prepare_production frames --manifest <manifest> --scene scene-05 [--render NEW.mp4]
.venv/bin/python -m scripts.review_edit approve --revision-result <revision result.json> --approved-by "<name>"
.venv/bin/python -m scripts.review_edit inspect --operation-dir "$OP"
```

TypeScript validation needs Node 22 on PATH, with the renderer's `node_modules`
installed.

The prepared production ID is the revision ID, so it gets its own
`prepared/productions/<project>/<revision>/` folder. The manifest's
`production.review_revision` records:

- the revision ID, sequence and chain;
- the base kind and checksums;
- the edited scenes;
- `human_visual_review` (`pending` or `approved`);
- `publication_status: not_authorized`.

The renderer schema enforces the last field as a literal.

`approve` writes `visual-approval.json` once. The file is bound to the
revision's composition checksum and records `scope: visual_only` and
`publication_status: not_authorized`. Neither field can hold any other value.
Visual approval changes nothing else:

- the manifest's `human_review_status` stays `pending`;
- `visual_fact_check_status` stays `not_fact_checked`;
- disclosure review and mastering remain separate gates.

A modified approval file makes preparation fail.

## The LiDAR revision

See [LIDAR_REVIEW.md](LIDAR_REVIEW.md#phase-55c-corrections) for the issue-by-issue
corrections, before/after comparisons and verification of revision
`4dcb0c42-f60d-4d44-8b66-36d2c2c4d865`.

## Known limitations

- **No new primitives.** The catalog v1 limits remain: no dim operation, no
  deflection indicator, no scene transitions. Edits can only rearrange,
  re-time within a beat, add, remove or restyle existing component types.
- **Advisory warnings are not gates.** Creative warnings such as
  `crowded_layout` or `excessive_elements` are recomputed and recorded, but they
  do not block acceptance, just as for generation.
- **Coordinates are hand-authored.** Edit files are written by a person or
  assistant. The validators catch structural, fit and coverage errors, not
  aesthetic ones, so every revision still needs rendered-frame review.
- **Encoded MP4 frames can differ in unchanged scenes.** x264 rate control and
  lookahead can change encoded frames near edited sections. Pixel identity is
  established from lossless Remotion stills.
