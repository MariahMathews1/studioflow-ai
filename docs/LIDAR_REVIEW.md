# LiDAR review preview — visual and factual review (Phase 5.5B)

**Status:** review preview only. It is not mastered, not fact-checked by a human,
and not authorised for publication. Human review and AI-disclosure review remain
pending.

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

## Visual issues found (not fixed: original artifacts preserved)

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

## Recommended corrections (owner decision; not applied)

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
