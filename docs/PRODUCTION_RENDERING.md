# Phase 5.5B — Generic production rendering

Renders any prepared production project. The video combines the generic visual
composition, the real narration audio and the existing word-timed captions. It
contains no topic-specific React scenes, geometry or logic. The output is a
**review preview**: it is not mastered and not authorised for publication.

## Pieces

| Piece | File | Role |
| --- | --- | --- |
| Preparation | `studioflow_ai/render/production.py`, `scripts/prepare_production.py` | Verifies artifacts and writes an isolated manifest and narration copy |
| Manifest contract | `renderer/src/production/manifest.ts` | Zod schema plus cross-artifact rules, checked before any frame renders |
| Composition | `renderer/src/production/Production.tsx`, `Root.tsx` id `Production` | `VisualCompositionView` + `<Audio>` + `Captions` |
| Verification | `prepare_production verify` | FFprobe checks of the rendered MP4 against its manifest, plus audio-content checks against the narration |
| Scene/frame review | `prepare_production frames` | Storyboard-derived windows, representative frames and Remotion commands; `--render` writes only that window to a new MP4 |
| IDE playback copy | `prepare_production ide-copy` | Verified copy with bit-identical H.264 and MP3 audio, for editors without an AAC decoder |

The Pilot, the `Visual-composition` entry and the synthetic demos are unchanged.

`--visual-result` also accepts a Phase 5.5C review revision's `result.json`. It is
prepared as production kind `review_revision`, in a folder named after the
revision ID, with `production.review_revision` provenance. See
[REVIEW_EDITING.md](REVIEW_EDITING.md).

## Preparation checks

`prepare_production` reuses the Phase 4.1 loaders (`load_storyboard`,
`load_captions`, `verify_identity`, `build_manifest`). It then adds these checks:

- **Composition integrity.** `--visual-result` is loaded with
  `visual.service.load_result`, which checks the request, outline, execution and
  simulation labels.
  - **Scene assemblies:** the scene store must load cleanly, so attempt and repair
    digests, assembly selections and saved results are all checked. The
    assembly must be one of the operation's **current** assemblies, with the
    operation in `awaiting_human_review`. Stale assemblies and incomplete or failed
    scene operations are refused.
  - **Exported files:** `renderer-input.json`, `composition.json` and
    `outline.json` must equal the validated result, and the composition is
    re-validated.
- **Identities.**
  - Project, workflow, revision and storyboard execution must match the narration
    manifest and the explicitly named storyboard.
  - The storyboard embedded in the visual request must equal the saved storyboard
    exactly, and the outline must equal `outline_from_storyboard`.
  - The composition identity (storyboard, script, script hash, narration
    fingerprint and hash) must match.
  - Captions and storyboard are checked against the narration as in Phase 4.1.
- **One timing authority.** Outline beat durations, accumulated from frame 0, must
  reproduce every storyboard scene and beat frame. The total must equal the
  narration frame count. Nothing is retimed.
- **Isolation.** Output goes to
  `renderer/public/prepared/productions/<project_id>/<production_id>/` (the
  production ID is the assembly ID). It never goes to `prepared/current`. The
  narration copy is hash-checked, and the manifest's audio path must be this
  folder's own copy. The folder is staged, then swapped in as a whole, so other
  productions and the pilot are never touched.
- **Read-only originals.** Workspace, narration, captions, storyboard and visual
  artifacts are only read.

The renderer repeats the cross-artifact checks in TypeScript:

- identity;
- the folder prefix, which must match the manifest's own path;
- audio isolation;
- the synthetic label;
- frame-exact scene and beat windows;
- full composition validation;
- the existing render-manifest rules (contiguous tiling, captions within the
  timeline, palette, caption area).

An invalid manifest throws in `calculateMetadata`, so nothing renders.

## Rendering

The view is a `VisualCompositionView` with the timeline readout off, plus the
narration `<Audio>` and `Captions`.

- **Guides.** `showGuides` turns on safe-area guides and caption timing
  provenance. It is off by default and off in review exports.
- **Synthetic content.** Synthetic compositions keep their existing
  "SYNTHETIC DEVELOPMENT DEMO" badge.
- **Real content.** Real compositions draw no badge, placeholder or debug
  overlay.
- **AI disclosure.** The AI narration disclosure travels in the manifest's
  `provenance.narration_notice` and is carried into mastering. Disclosure review
  remains a publication gate.

## Audio-content verification

FFprobe can only show that an AAC stream exists. `verify` also decodes the
rendered audio and the prepared `narration.wav`, whose sha256 must equal
`manifest.audio.sha256`. It compares the two as 8 kHz mono, in pure standard
library code with 10 ms RMS envelopes. Every check must pass:

| Check | Rule |
| --- | --- |
| `narration_audible` | rendered RMS > −50 dBFS and peak > −30 dBFS |
| `narration_level_preserved` | rendered RMS within 3 dB of the narration |
| `narration_content_matches` | envelope correlation ≥ 0.9 and waveform correlation ≥ 0.8, at the best lag within ±200 ms |
| `narration_synchronized` | that best lag is within one frame (33.3 ms) |
| `narration_complete` | ≥ 98 % of the narration's speech windows are audible in the render, and the render is no shorter than the narration |
| `captions_synchronized_with_speech` | every caption's on-screen interval contains audible speech in the render |

Each failure has its own regression test: silent, inaudible, different,
shifted (120 ms), truncated, caption-over-silence and modified narration copy.

## Playback in VS Code (no AAC decoder)

VS Code's built-in media preview uses Electron's bundled `libffmpeg`. It ships
H.264, MP3, Vorbis, FLAC and PCM decoders but **no AAC decoder**, so an AAC
review shows the picture and plays silence. `ide-copy` makes a separate file for
in-editor review:

- It verifies the AAC source first.
- It copies the H.264 stream bit for bit and transcodes only the audio to MP3
  (192 kbps, 48 kHz stereo).
- It re-runs the content checks on the copy and refuses to overwrite.
- It deletes a copy that fails verification.

The AAC review remains the mastering input. Platform uploads keep AAC: TikTok
and other players decode it.

## Commands (LiDAR example)

```sh
# 1. Prepare (offline, read-only on originals)
.venv/bin/python -m scripts.prepare_production \
  --workflow-id 671a7139-aa42-4fc8-aebf-da1fe25c27a7 \
  --script-id ecbc3c6e-22c1-4aed-9a09-b0da0c5f2ed8 --revision 1 \
  --narration-fingerprint b549b1d3664e2e50 \
  --storyboard-execution d0f00f50-35d6-4f99-8dc2-dbf30f1a13c8 \
  --caption-fingerprint 489edbc9689dd15a \
  --visual-result data/visual-compositions/5055c238-e328-4107-9231-14505531563b/f198e721-3080-4e1b-b51a-773b86bec9d6/scene-operations/fa9845c8-18e8-4a5f-b0a7-2aa5a31327d0/assemblies/1b90c544-745c-44c6-a0a3-ed3af73e57ec/fa9845c8-18e8-4a5f-b0a7-2aa5a31327d0/result.json

# 2. Studio preview (choose "Production"; add "showGuides":true for safe-area guides)
cd renderer && npx remotion studio src/index.ts \
  --props='{"manifestPath":"prepared/productions/5055c238-e328-4107-9231-14505531563b/1b90c544-745c-44c6-a0a3-ed3af73e57ec/production-manifest.json"}'

# 3. Full render (from renderer/)
npx remotion render src/index.ts Production \
  ../data/renderer/out/productions/5055c238-e328-4107-9231-14505531563b/1b90c544-745c-44c6-a0a3-ed3af73e57ec/review-preview.mp4 \
  --codec=h264 --audio-codec=aac \
  --props='{"manifestPath":"prepared/productions/5055c238-e328-4107-9231-14505531563b/1b90c544-745c-44c6-a0a3-ed3af73e57ec/production-manifest.json"}'

# 4. Verify (from the repository root)
.venv/bin/python -m scripts.prepare_production verify \
  --video data/renderer/out/productions/5055c238-e328-4107-9231-14505531563b/1b90c544-745c-44c6-a0a3-ed3af73e57ec/review-preview.mp4 \
  --manifest renderer/public/prepared/productions/5055c238-e328-4107-9231-14505531563b/1b90c544-745c-44c6-a0a3-ed3af73e57ec/production-manifest.json

# 5. IDE playback copy (MP3 audio; new file, never overwrites)
.venv/bin/python -m scripts.prepare_production ide-copy \
  --video data/renderer/out/productions/5055c238-e328-4107-9231-14505531563b/1b90c544-745c-44c6-a0a3-ed3af73e57ec/review-preview.mp4 \
  --manifest renderer/public/prepared/productions/5055c238-e328-4107-9231-14505531563b/1b90c544-745c-44c6-a0a3-ed3af73e57ec/production-manifest.json \
  --output data/renderer/out/productions/5055c238-e328-4107-9231-14505531563b/1b90c544-745c-44c6-a0a3-ed3af73e57ec/review-preview-v2-ide-mp3.mp4

# Playback: QuickTime plays either file; VS Code needs the MP3 copy
open data/renderer/out/productions/5055c238-e328-4107-9231-14505531563b/1b90c544-745c-44c6-a0a3-ed3af73e57ec/review-preview.mp4
code data/renderer/out/productions/5055c238-e328-4107-9231-14505531563b/1b90c544-745c-44c6-a0a3-ed3af73e57ec/review-preview-v2-ide-mp3.mp4
```

Run the commands from the repository root (Studio and render from `renderer/`), with
Node 22 on PATH. Mastering follows owner review. The production manifest has the
`identity`/`video`/`audio`/`provenance` sections that `scripts.master_video
--render-manifest` requires. Pass explicit `--input`/`--output` paths, never the
pilot defaults.

## Known limitations

- **No scene transitions.** Storyboard `transition_in` values (for example
  crossfade) are not implemented by the generic renderer, so scenes hard-cut.
- **Catalog v1 limits.** There is no "dim" operation, no deflection indicator
  primitive and no dense 3D point cloud (see LIDAR_PRODUCTION.md gap 5).
- **Approximate highlighting.** Caption word highlighting is only as accurate as
  local recognition. Words with estimated timing are recorded in the manifest.
- **Editor playback.** In VS Code, use the `ide-copy` output (see above).
- **Unlabelled contact sheets.** There is no FFmpeg `drawtext` and no Pillow, so
  the sheets have no frame labels; an `index.json` lists frame order instead.
