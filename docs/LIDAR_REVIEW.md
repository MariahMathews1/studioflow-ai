# LiDAR review preview — visual and factual review (Phase 5.5B)

**Status (Phase 5.5D):** review revision `4dcb0c42-…` is visually approved by
the owner and mastered (verified). It is **not authorised for publication**:
human factual, storyboard, captions, AI-disclosure and final-video reviews remain
open; see [Phase 5.5D](#phase-55d-mastering-and-publication-package). The
5.5B sections below describe the original preview.

## Identities and output

| | |
| --- | --- |
| Project / workflow | `5055c238-…` / `671a7139-…` |
| Script / revision / narration / captions | `ecbc3c6e-…` r1 / `b549b1d3664e2e50` / `489edbc9689dd15a` |
| Storyboard / execution | `f198e721-…` / `d0f00f50-…` |
| Visual execution / assembly | `fa9845c8-…` / `1b90c544-…`: 8 provider attempts, 1 accepted offline repair (Scene 05) |
| Prepared manifest | `renderer/public/prepared/productions/5055c238-…/1b90c544-…/production-manifest.json` |
| Review MP4 | `data/renderer/out/productions/5055c238-…/1b90c544-…/review-preview.mp4` (11.2 MB) |

FFprobe on the decoded file reports:

- **Video:** H.264 High, yuv420p, 1080 × 1920, 30/1 fps, **2,078 decoded
  frames**, 69.267 s.
- **Audio:** AAC-LC stereo, 48 kHz, 69.269 s.
- **Timing:** both streams start at 0, and the audio covers the 69.25 s narration.
- **Level:** mean −25.8 dB, peak −3.9 dB, before mastering.

All `prepare_production verify` checks pass, including the audio-content checks
added after the owner's report. Captions are `partially_estimated`:
3 words have estimated timing and there are 7 caption warnings.

## Audio investigation: owner reported "no audible audio"

The MP4's audio was correct. The owner's player could not decode it.

| Measure | Original narration WAV | Review MP4 (AAC) | IDE copy (MP3) |
| --- | --- | --- | --- |
| Format | PCM s16le, 24 kHz mono, 69.25 s | AAC-LC, 48 kHz stereo, 69.269 s | MP3, 48 kHz stereo, same H.264 bitstream |
| volumedetect mean / max | −25.8 / −4.0 dB | −25.8 / −3.9 dB | n/a |
| EBU R128 integrated / LRA | −25.3 LUFS / 3.0 LU | −22.4 LUFS (+3 dB from two identical channels) / 3.0 LU | n/a |
| silencedetect (−50 dB, ≥ 1 s) | 5 pauses | the same 5 pauses | n/a |
| 8 kHz RMS / peak | −26.0 / −4.9 dBFS | −26.02 / −4.86 dBFS | −26.29 / −5.14 dBFS |
| Envelope / waveform correlation | n/a | 1.0 / 0.9989 | 1.0 / 0.9988 |
| Offset / speech coverage | n/a | 0.0 ms / 100 % | 0.0 ms / 100 % |
| Captions without speech | n/a | none | none |

- **The audio is correct.** Left and right are identical (L−R at −91 dB), so
  nothing cancels on a mono speaker. Both tracks have the default disposition,
  the same as the pilot.
- **Root cause: playback environment.** VS Code 1.140's bundled Electron
  `libffmpeg.dylib` exports no AAC decoder. Its media preview showed the picture
  and played silence.
- **Fix: reusable, not LiDAR-specific.** `prepare_production ide-copy` makes a
  verified MP3-audio copy. Separately, `verify` now checks audio content, so a
  silent or wrong stream can no longer pass because it exists.
- **Corrected file:** `data/renderer/out/productions/5055c238-e328-4107-9231-14505531563b/1b90c544-745c-44c6-a0a3-ed3af73e57ec/review-preview-v2-ide-mp3.mp4`. The original
  `review-preview.mp4` is unchanged by hash.
- **Loudness:** the narration is quiet (−25.3 LUFS before mastering). Phase 4.4
  mastering normalises it to the platform target.

## Frames reviewed

Sixty frames were extracted from the final MP4: an early, middle and late frame of
each of the 20 beats. They are in `…/frames/frame-NNNN.png`. Per-scene contact
sheets are in `…/contact-sheets/scene-0N.png`, with frame order in `index.json`.
Full frames were inspected at 1:1 where the sheets showed a possible issue.

Checked for every frame:

- **Captions:** they stay in the 1320–1580 band, and visual content ends by
  y ≈ 1260. No caption overlap occurs.
- **Badges and overlays:** no synthetic badge, placeholder or debug overlay
  appears.
- **Pulse paths:**
  - Scenes 02 and 03 draw the outgoing pulse sensor→wall in cyan (`s02_e03/e04`,
    `s03_e02/e04`) and the return wall→sensor in purple (`s02_e06/e07`,
    `s03_e03/e05`). Directions are correct.
  - Scene 01's marker travels one way (`s01_e05`), matching the opening question.

## Visual issues found in the 5.5B preview (issues 1–5 and 9 corrected in [Phase 5.5C](#phase-55c-corrections); originals preserved)

| # | Scene / element | Frames | Issue | Severity |
| --- | --- | --- | --- | --- |
| 1 | scene-05 `s05_e08` beam (layer 11) over `s05_e07` diagram (layer 10) | ≈1241–1585 | The beam starts at the sensor **centre** and runs through part centres, drawing a line through the "Sensor", "Mirror 1" and "Mirror 2" labels (strike-through look) | High |
| 2 | scene-05 `s05_e07` illustrative tag "Conceptual schematic" | 1201–1585 | The tag at the box's top-right covers the top of the Mirror 2 node | Medium |
| 3 | scene-06 `s06_e06` labels X/Y/Z/"(x, y, z)" (layer 6) under the points of `s06_e07` (layer 7) and `s06_e11` (layer 11) | ≈1767–2078 | "(x, y, z)" and "Y" are partly hidden. Three stacked grids give 28 glowing markers that overlap each other and the "Illustrative" tag (`s06_e02`) | High |
| 4 | scene-06 `s06_e08` part `wall` (label null), `s06_e10` ray | ≈1874–2078 | An empty unlabelled box; the ray from it ends in empty space right of the X marker (≈790, 802). The storyboard's "Point cloud" label for this beat is missing | Medium |
| 5 | scene-02 `s02_e05` "Laser pulse" (y 500–585) | ≈170–300 | Text sits on the top border of diagram `s02_e02` (y 550) | Low |
| 6 | all scene boundaries | 92, 452, 755, 1118, 1585 | Hard cuts. Storyboard `transition_in` is not implemented by the generic renderer | Low |
| 7 | scene-05 beats 03–05 | 1348–1585 | No vertical/horizontal deflection indicator, and no "Mirror 2: horizontal" text, so beat 04 (38 frames) relies on narration and highlight alone. The schematic is not dimmed in beat 05, and the qualification appears below it rather than above (catalog v1 limits) | Medium |
| 8 | scenes 01, 02, 04 | throughout | Content sits in the upper half, leaving y ≈ 1000–1280 largely empty. Not broken, but under-uses the frame | Low |
| 9 | scene-04 beat 02 | 847–958 | The storyboard text "÷ 2" appears only with the equation in beat 03 (958+) | Low |

No text clipping at frame edges, no animation jumps inside a scene, and no
mid-scene empty frames were found. Elements disappear only at scene cuts (issue 6).

## Factual review against the approved script and research

| On-screen | Script / evidence | Verdict |
| --- | --- | --- |
| "Total path = c × t" (`s03_e09`) | "multiplying that speed by the travel time gives the total distance" | Correct |
| "Distance = c × t ÷ 2", "c: light speed", "t: round-trip time" (`s04_e06–e08`) | Script summary; Blickfeld: "measured round-trip time", "divided by 2" | **Correct round-trip equation** |
| "Out" / "Back" (`s03_e08`, `s04_e02`) | "the trip to the wall and back" | Correct (shown as two stages) |
| "Mirror 1: vertical" (`s05_e09`) | Script: "one … vertically, the other horizontally". Blickfeld: "The first mirror deflects the beam vertically, the second one horizontally" | More specific than the script but **supported by the source** (flagged `new_factual_claim_review`) |
| "One Blickfeld device" (`s05_e06`, 1201–1585), "One device's design", "Not every LiDAR" (`s05_e10/e11`, ≈1457–1585) | "That's one device's design, not a rule for every LiDAR" | **Qualification is clear and visible** for the whole mirror segment |
| "Conceptual schematic" tag (`s05_e07`) | Storyboard: conceptual, not to scale | Correct labelling |
| "Point cloud", "(x, y, z)", X/Y/Z axes, "Illustrative" tag (`s06_e02`) | NOAA: "Each point in the point cloud has three-dimensional spatial coordinates" | Correct concept. It is an **illustrative** 2D projection of made-up points and is labelled as such. Label legibility needs fixing (issue 3) |
| "Pulsed time-of-flight LiDAR", "Pulsed LiDAR", "One measurement at a time" | Script verbatim or paraphrase | Correct |

No new unsupported factual claim was found. The assembly's 46 creative warnings
(including 15 `new_factual_claim_review`) were reviewed against the elements
above; the flagged elements carry supported wording. Visual fact-check status
remains `not_fact_checked` until the owner reviews it.

## Recommended corrections (5.5B; applied in Phase 5.5C)

The accepted composition artifacts were **not** rewritten. Fixing issues 1–5
requires versioned review edits of the selected scene results. Phase 5.4.2 repair
applies only to *failed* attempts, so a review-edit path for *accepted* scenes
would be new work. Alternatively, the owner can explicitly authorise regenerating
Scenes 05/06, which is billable and outside the current call ceiling. Suggested
edits:

- **Issue 1:** start the beam at the sensor's right edge, and/or move the beam
  below the diagram in the paint order.
- **Issue 2:** move the Mirror 2 node down (part y ≥ 0.2), or rely on another
  element's illustrative tag.
- **Issue 3:** merge the three grids into one with ≤ 12 well-spaced points, put
  the labelled axis points on the top layer, and keep axis labels clear of points.
- **Issue 4:** label the second node, or remove it and the ray.
- **Issue 5:** move "Laser pulse" above y 520 or inside the panel.

## Phase 5.5C corrections

The issues above were corrected by versioned review revision
`4dcb0c42-f60d-4d44-8b66-36d2c2c4d865` (sequence 1, base: assembly `1b90c544-…`),
built with the generic workflow in [REVIEW_EDITING.md](REVIEW_EDITING.md):

- edit input: `data/review-edits/lidar-review-edit-01.json` (sha256 `4ee9105a…`);
- revised composition sha256: `8264932b…`.

The original attempts, repairs, assembly, prepared production and 5.5B renders are
byte-identical: all 157 files checked before and after. Narration, captions,
storyboard, script and timing are unchanged.

| # | Correction | Elements |
| --- | --- | --- |
| 1 | The beam is split into two edge-to-edge legs of the same `path_tracing` style, inside the original beat-02 trace window. Leg 1 runs from the Sensor's right edge to Mirror 1's left edge (0.30–0.50). Leg 2 leaves Mirror 1's top edge vertically and enters Mirror 2's left edge (0.52–0.92). No line crosses a label. | `s05_e07` parts, `s05_e08`, new `s05_e12` |
| 2 | Nodes are lowered (Sensor and Mirror 1 to y 0.56, Mirror 2 to y 0.24). The tag stays anchored to the panel corner, as catalog v1 requires, and no longer covers anything. | `s05_e07` |
| 3 | The cloud has 12 dots instead of 28: 6 in beat 01, 3 in beat 03 and 3 in beat 05. All are well spaced and clear of the X/Y/Z labels, the "(x, y, z)" label and the "Illustrative" tag. The labelled axis points are painted on top (layer 13). | `s06_e02`, `s06_e07`, `s06_e11`, `s06_e06` |
| 4 | The second node is labelled "Wall", and the diagram is 430 px wide for text fit. The pulse runs Sensor → Wall → back. The ray now runs from the Wall's top edge to the highlighted (x, y, z) point. | `s06_e08`, `s06_e09`, `s06_e10` |
| 5 | "Laser pulse" moved inside the panel (y 590–675, x 350–730), above the outward path. | `s02_e05` |
| 9 | The storyboard's beat-02 "÷ 2" now appears under the one-way panel (beat 02, 0.62–0.85) and exits as the equation builds (beat 03, 0–0.08). Storyboard timing is untouched; the equation's own build is unchanged. | new `s04_e09` |

- **Remaining limitations (not addressed: catalog v1).**
  - Issue 6: hard cuts.
  - Issue 7: there is no deflection indicator or dimming. Leg 2's vertical turn
    now visually echoes "Mirror 1: vertical", but "Mirror 2: horizontal" is
    still carried only by narration and highlight.
  - Issue 8: the upper-half layout of Scenes 01, 02 and 04.
- **Facts and qualifications.**
  - Preserved: every claim link, "One Blickfeld device", "One device's design",
    "Not every LiDAR", "Conceptual schematic", "Illustrative" and the equation.
  - New text and warnings:
    - "÷ 2" is storyboard text.
    - "Wall" is flagged `new_text_requires_fact_review` for Scene 06; it
      repeats the Scene 02 storyboard label.
    - Four new advisory creative warnings: `excessive_elements` and
      `crowded_layout` (Scene 04), `crowded_layout` (Scene 05 beat 05), and
      `new_factual_claim_review` for `s04_e09`.
  - Visual fact-check status remains `not_fact_checked`.

### Verification of the revision

- **Validation.** Python validator: passed. Renderer TypeScript validator and
  pre-render preparation: passed. Unchanged scenes 01 and 03 are identical in the
  composition JSON.
- **Render.**
  - Output: `data/renderer/out/productions/5055c238-…/4dcb0c42-…/review-preview.mp4`,
    10.6 MB.
  - H.264 1080 × 1920, 30 fps, 2,078 decoded frames, 69.267 s, AAC stereo.
  - All 15 `verify` checks pass. Audio: RMS −26.02 dBFS against −26.0 for the
    narration, envelope correlation 1.0, waveform correlation 0.9989, 0 ms
    offset, 100 % speech coverage, no caption over silence.
- **IDE copy.** `review-preview-ide-mp3.mp4` passes all checks, with a
  bit-identical H.264 stream.
- **Unchanged pixels.**
  - Lossless Remotion stills of 12 representative frames are pixel-identical
    between the two productions: 6, 46, 89, 458, 523, 600, 674, 752, 801, 1124,
    1156 and 1190, covering Scene 01, Scene 03, Scene 04 beat 01 and Scene 05
    beat 01.
  - Decoded MP4 frames: Scene 01 matches 92/92 and Scene 03 matches 302/303.
    Differences elsewhere are encoder effects (see REVIEW_EDITING.md).
- **Review artifacts.** In the same folder:
  - `frames/`: 60 frames, 3 per beat, with `index.json`;
  - `contact-sheets/scene-0N.png`;
  - `comparisons/`: 14 before | after pairs (left = 5.5B, right = revision)
    for Scenes 02, 04, 05 and 06.
- **History and pilot.** The 5.5B review still verifies against its own
  manifest. Eight pilot stills are byte-identical to the Phase 5.5B baseline, and
  `prepared/current` hashes are unchanged.
- **Status (end of 5.5C).** Owner visual approval was pending. Publication
  remained unauthorised. See Phase 5.5D below.

## Phase 5.5D mastering and publication package

- **Visual approval.** Recorded on 2026-12-12 at 19:41:08 UTC, after the
  owner's explicit confirmation: approved by "Channel owner", scope
  `visual_only`, publication `not_authorized`. It is stored at
  `review-revisions/0001-4dcb0c42-…/visual-approval.json`.
- **Label and warning review.** These are assistant findings, recorded in the
  package. They are not owner approval.
  - **"Wall"** (`s06_e08`) names the example target in the sensor–wall–back
    diagram. It matches the approved narration, the storyboard's beat
    description and the Scene 02 labels. It is illustrative and adds no
    measurement claim. Supported.
  - **"÷ 2"** (`s04_e09`) is the storyboard's own beat-02 text and restates
    the narration and equation. Supported.
  - **16 `new_factual_claim_review` flags.** Every flagged string is a label
    or a restatement of approved content.
  - **Layout heuristics.** 11 `crowded_layout`, 4 `excessive_elements` and 3
    `possible_text_collision`. Rendered frames, contact sheets and comparisons
    show no clipped, overlapping or illegible text.
  - **16 `unsupported_visual_requirement` and issues 6–8.** These are catalog
    v1 stylistic limits, not factual problems.
- **Preflight and spot check.** All binding checks pass, and the 15
  review-video checks pass. The spot check compares six scene mid-frames
  (46, 272, 603, 936, 1351 and 1831): 39–43 dB PSNR, with every frame above
  the 30 dB threshold.
- **Master.** The loudness table is in [MASTERING.md](MASTERING.md#generic-productions-phase-55d).
  All 26 checks pass. The master is 9.4 MB, SHA-256 `2dc23f1e…`.
- **Package.**
  - Location: `data/publication/5055c238-…/4dcb0c42-…/`. The metadata input is
    `data/publication-inputs/lidar-4dcb0c42-metadata.json`.
  - **Title:** "How LiDAR Measures Distance With Light".
  - **Hashtags:** #LiDAR #Physics #Science #STEM #Engineering #LearnOnTikTok.
  - **Cover:** frame 2072 (the finished point cloud, caption-free).
  - **Description.** Each of its four factual sentences maps to an approved
    research claim. It ends with the illustrative-diagram and AI-voice
    disclosure and the sources.
- **Platform policy (checked 2026-12-12).**
  - TikTok's Community Guidelines (integrity and authenticity, effective
    2026-09-24) require labels on AI-generated content showing realistic
    scenes or people. They do not address synthetic voices.
  - The AI-generated content support article was unavailable.
  - Two owner decisions remain open: how the label applies in the app, and
    whether to apply it. Applying it is the conservative choice.
- **Readiness.** 4 of 12 gates are complete: visual approval, mastering,
  narration sync and the label/warning review. **Open:**
  - script publication approval (scope `narration_development_only`);
  - human factual review (the automated fact check supports 4/4 claims and
    7/7 assertions, but human approval is `not_approved` and the visual
    fact-check is `not_fact_checked`);
  - storyboard review;
  - captions review;
  - the AI disclosure checklist;
  - the platform policy;
  - final video review;
  - publication authorisation.
- **Not authorised for publication.**
- **History and pilot.** All 342 pre-existing files checked are byte-identical,
  including the pilot master and prepared copies, the 5.5B and 5.5C renders and
  every revision.
