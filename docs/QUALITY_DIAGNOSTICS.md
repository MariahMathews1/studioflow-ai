# Visual-quality diagnostics — Phase 5.6B.1

Stabilized 2026-12-15. These local, deterministic checks are advisory. A clean
report is not visual approval, factual verification or permission to publish.
The CLI reads existing prepared productions; it makes no provider calls and does
not load credentials, change spending records or regenerate video.

## Implemented

- `visual/collisions.py`: scene-local presence/settled windows, text regions,
  layer-aware occlusion, text overlap, panel-edge straddling, path/marker crossings,
  illustrative-tag coverage, informational overlays and fade handovers.
- `visual/motion_checks.py`: abrupt fades/appearances and marker handovers.
- `render/frame_analysis.py` and `motion_diagnostics.py`: decode video with FFmpeg,
  detect local change spikes, jumps and potential flashing; explain cuts, caption
  boundaries and supported stepped motion. Caption changes within scenes remain
  independently checked. Flash analysis is independent of cut classification.
- `render/contact_sheet.py`: numbered whole-production PNG pages and JSON index,
  labelled by scene/beat, frame and timestamp. Configurable per-beat or every-N
  sampling; interval sampling always includes scene starts. Page height follows
  occupied rows, including a shorter final page.
- `render/quality_report.py`: sorted findings, severity/confidence, frame ranges,
  reasons and suggestions, stored/current warning comparison, input checksums,
  optional decoded-frame analysis and contact sheets; JSON and Markdown output.

## Commands

From the repository root, use the README Python environment and Node 22 PATH.
`MANIFEST` means an existing `renderer/public/prepared/productions/<project>/<production>/production-manifest.json`;
`VIDEO` means its existing review MP4. These commands decode, never render video.

```sh
.venv/bin/python -m scripts.review_diagnostics report --manifest "$MANIFEST" --video "$VIDEO" --contact-sheet-per-beat 2
.venv/bin/python -m scripts.review_diagnostics contact-sheet --manifest "$MANIFEST" --video "$VIDEO" --every 60
```

Optionally pass `--visual-result` to compare stored/current creative warnings.
Without `--video`, report analyzes composition geometry/motion only. Default
output is a fresh `data/renderer/out/productions/<project>/<production>/review/quality-<UTC timestamp>/`
or `contact-sheet-<UTC timestamp>/` directory. `--output-dir` chooses an explicit
new directory. Existing directories are refused, including two invocations in the
same second; retry with a fresh output name. Reports write analysis artifacts only.

## Root causes and stabilization

The original focused run reproduced one failure and nine errors:

| Problems | Origin | Correction |
| --- | --- | --- |
| Three panel tests and contact-sheet class setup | Invalid fixture: technical diagrams had zero parts, forbidden by the unchanged contract | Give default synthetic panels a small unlabelled node away from the tested text; explicit parts remain explicit |
| Five rendered-motion tests | Invalid fixture: second-scene animations referenced first-scene beats | Deep-copy and namespace fixture animation beat IDs per scene, preserving beat ordinal and caller data |
| Settled collision start assertion | Incorrect expectation: entrance begins at frame 18 but ends at frame 30 | Assert frame 30, when both elements are settled, consistent with the finding's reason |

Fixing setup exposed two additional problems: the consolidated report had the
same timing expectation (corrected to frame 30); the partial contact-sheet page
was incorrectly expected to have two rows (assert occupied rows instead).
The now-runnable cut regression exposed a real implementation defect: caption
cells were classified before the known scene cut, so a backdrop cut became a
false caption-discontinuity warning. Classify cuts first, once per frame spike.
A new regression still flags unexpected caption-band changes inside a scene.
No validation, thresholds or production-specific exceptions were changed.

## LiDAR reproduction

Re-ran reports against both existing 2,078-frame review MP4s, with their matching
prepared manifests and visual results. New reports (UTC) are beneath:
`data/renderer/out/productions/5055c238-e328-4107-9231-14505531563b/`.

| Production | New review directory | Actionable | Informational | Contact sheet |
| --- | --- | --- | --- | --- |
| Original `1b90c544-745c-44c6-a0a3-ed3af73e57ec` | `review/quality-20261215T125047Z` | 6 (1 high, 1 medium, 4 low) | 11 | 40 tiles, 2 pages |
| Corrected `4dcb0c42-f60d-4d44-8b66-36d2c2c4d865` | `review/quality-20261215T125052Z` | 0 | 12 | 40 tiles, 2 pages |

Original findings: tag/text overlap, tag covering diagram content, text crossing
a panel edge, and three marker/text crossings. Corrected stored collision warnings
recompute from 3 to 0; original warnings recompute from 3 to 4. Other creative
warnings (crowding, unsupported requirements, factual review) remain; zero
*actionable diagnostics* does not mean every editorial concern is resolved.
Historical reports, attempts, assemblies, review revisions and masters are retained.

## Limits and deferred work

- Collision geometry is estimated, not browser glyph measurement. Some components
  use coarse boxes; moving paths are conservative swept geometry rather than
  frame-by-frame transformed shapes. Multiline text bounds are approximate.
- Fade-only overlaps and text wholly over a lower panel are heuristically
  intentional. Inspect rendered frames; this cannot infer editorial intent.
- Frame analysis uses 54×96 grayscale, a 6×8 grid and a separate caption band.
  Spike minimum 6 gray levels, ratio 3, neighbor floor 0.75; neighboring change
  above 1.5 indicates motion. Small or gradual defects can be missed. A cut can
  hide an unrelated caption change at that same instant.
- Flash checks use luminance change 0.1, darker state below 0.8, more than six
  transitions per 30 frames, full frame and 2×2-cell regions. They assume the
  project's 30 FPS format; they are not a photosensitivity certification and
  do not implement saturated-red checks.
- Decoded frames are held in memory; this is designed for short productions.
  Inputs must be matching prepared artifacts; this is not a replacement for
  production binding/audio verification or structural validation.
- Output timestamps vary; findings and sampled frames for unchanged inputs are
  deterministic. No automatic corrections or approval changes occur.
- B1 TypeScript advisory warning parity is open. Structural Pydantic/Zod and
  validator parity remain unchanged. B3 is paginated rather than a single image
  capped at 64 tiles. General static-start/freeze detection remains limited.
- B0: see [the pinned-version licensing review](RENDERER.md#b0-licensing-and-telemetry-review-2026-12-15).
  No technical flag requirement is unresolved; owner eligibility and future
  version/business changes require re-evaluation.
- Phase 5.6B.2 remains B4 pacing, B5 readable holds/hierarchy, B8 continuity,
  B9 versioned prompt rules and B10 kit-promotion policy. Phase 5.6B.3 remains
  B6 in-window transitions and B7 camera. Neither phase has begun.

## Verification

See the stabilization verification results below. Synthetic tests cover real
text collisions, disjoint visibility, fade handovers, occlusion, tag/marker
collisions, abrupt motion, smooth motion with an injected jump, rapid versus slow
luminance changes, cuts, expected/unexpected caption changes, sampling, pagination,
frame-count mismatch and overwrite refusal. Test media is temporary synthetic
FFmpeg input only; neither production video is regenerated.

The single ordinary renderer skip is `externalValidation.test.ts`, a bridge that
requires `STUDIOFLOW_VALIDATE_INPUT` and `STUDIOFLOW_VALIDATE_OUTPUT`. Python
review-edit tests supply these and run that bridge against valid/invalid inputs.
It is not an unimplemented renderer feature or a missing prepared production.

### Stabilization results (2026-12-15)

- `.venv/bin/python -W error -m unittest discover -s tests -v`: **601 passed**.
- Focused diagnostics, also with warnings as errors: **23 passed**.
- `npm test` in renderer: **171 passed, 1 intentionally skipped**, explained above.
- `npm run typecheck`: passed.
- `python -m scripts.export_visual_contracts --check`: up to date, no writes.
- `python -m scripts.dev_skills verify`: all three pinned installs verified.
- `python scripts/verify_environment.py`: **6/6 passed**, documented Node 22 PATH.
- `git diff --check`: passed.
- SHA-256 comparison: **468 pre-existing files** under `data/` and
  `renderer/public/prepared/` unchanged, including spending/workspace databases,
  historical reports, source artifacts, previews and both mastered videos.
  New timestamped analysis reports/contact sheets are the only added data outputs.
- Spending remains 17 settled requests, $0.270577, no unresolved reservations.
  No paid requests, credentials, dependencies, production generation, commit or
  publication were involved. Test media was temporary synthetic input only.

### Owner-machine reproduction with local productions (2026-12-15)

This follow-up uses the actual local prepared pilot/production artifacts and
existing MP4s. The source-only results supplied by the owner (600 Python tests,
164 renderer tests with 6 skips) are a separate environment baseline, not results
rerun here. The remaining ordinary renderer skip locally is the external-validator
bridge; artifact-conditional tests run with the local preparations present.

All three fresh reports below analyze 2,078 decoded frames and include 40 tiles
on two contact-sheet pages. They live under
`data/renderer/out/productions/5055c238-e328-4107-9231-14505531563b/`:

| Input | Production | New review directory | Actionable | Informational |
| --- | --- | --- | --- | --- |
| Original review MP4 | `1b90c544-745c-44c6-a0a3-ed3af73e57ec` | `review/quality-20261215T134044Z` | 6 | 11 |
| Corrected review MP4 | `4dcb0c42-f60d-4d44-8b66-36d2c2c4d865` | `review/quality-20261215T134048Z` | 0 | 12 |
| Existing `data/publication/<project>/<production>/final-master.mp4` | `4dcb0c42-f60d-4d44-8b66-36d2c2c4d865` | `review/quality-20261215T134051Z` | 0 | 12 |

Each report uses its production's matching prepared manifest and saved visual
result. Both preview findings lists exactly match their December 12 historical
reports; the master's findings list also matches the corrected historical preview.
No thresholds, expectations or production inputs were changed to achieve these
results. The original retains one high, one medium and four low findings.
To reproduce the master report, use the corrected production's manifest and
visual result with `--video data/publication/<project>/<production>/final-master.mp4`.
These are quality-diagnostic comparisons, not a new mastering or approval action.

Owner-machine verification completed successfully:

- Full Python suite with `-W error`: **601 passed**, no skips; 124.501 seconds.
  This includes `test_renderer_validator_reports_ok_and_issues`, which runs the
  external TypeScript validator bridge with its explicit input/output files.
- Full renderer suite with local production artifacts: **171 passed, 1 skipped**
  (external bridge without input/output variables in the ordinary renderer run).
- TypeScript typecheck: passed; generated contracts: current.
- Installed `remotion-markup`, `remotion-render`, `remotion-docs`: all verified
  against the lock; no installation or dependency changes.
- Environment verification: **6/6 passed** with Python 3.12.16 and Node 22.24.0.
- `git diff --check`: passed.
- SHA-256 checked all **478 files present before this follow-up** under `data/`
  and `renderer/public/prepared/`: no changes or deletions, including the spending
  and workspace databases, historical artifacts, pilot master and LiDAR master.
  The count includes the earlier stabilization's analysis outputs (the earlier
  468-file comparison remains a separate historical record).
- Ledger remains **17 settled requests, $0.270577, zero unresolved reservations**.

Only new diagnostic reports/contact sheets and this documentation were added or
updated during owner-machine verification. No application code changed in this
follow-up, no production video was regenerated, and no credentials, paid calls,
commit, publishing or Phase 5.6B.2 work were involved.

## Phase 5.6B.2 extension

Reports now also include advisory creative findings, per-finding timestamps,
creative thresholds and continuity metadata availability. See
[CREATIVE_QUALITY.md](CREATIVE_QUALITY.md). Historical six/zero/zero totals above
are the Phase 5.6B.1 baseline; new creative findings are additional, never repairs
or retroactive changes to those reports. Existing v1 report fields remain; new
metadata and `summary.actionable_by_source` identify this expanded coverage.
