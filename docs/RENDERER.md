# Remotion renderer (Phase 4.1)

Phase 4.1 adds an independent Remotion project in `renderer/`. It previews the pilot
timeline in Remotion Studio. Scene 01 is fully animated, the other five scenes are
labeled placeholders, and narration audio and synchronized captions run throughout.
This is a development preview. Nothing here is reviewed, approved or authorized for
publication.

## Installation

Requires Node 22.12 or newer (`engines`: `>=22.12 <23`). On this Mac, put Homebrew's
Node 22 ahead of the older nvm Node 16 in each shell first:

```bash
export PATH="/opt/homebrew/opt/node@22/bin:/opt/homebrew/bin:$PATH"
cd renderer
npm ci                        # exact versions from package-lock.json
npx remotion browser ensure   # one-time Chrome Headless Shell download for rendering
```

Pinned versions (all exact; every `@remotion/*` package in the lockfile is 4.0.549):

| Package | Version | Role |
| --- | --- | --- |
| remotion, @remotion/cli, @remotion/media, @remotion/fonts | 4.0.549 | Composition, Studio/render CLI, audio, local font loading |
| react, react-dom | 19.3.1 | UI runtime |
| zod | 4.6.7 | Runtime manifest validation |
| typescript | 5.9.3 | Type checking (kept on 5.x; see ADR-050) |
| vitest | 5.1.2 | Renderer unit tests |
| @types/react / @types/react-dom | 19.3.3 / 19.3.0 | Types |

## Asset preparation

The renderer never reads `data/` directly. A Python operation loads the actual saved
production files and verifies them. It then writes a derived, renderer-readable copy
to the ignored `renderer/public/prepared/current/` folder. Run it from the
repository root:

```bash
.venv/bin/python -m scripts.prepare_render \
  --workflow-id 66639639-c0f3-47d9-b8dc-2c38de026d6d \
  --script-id 004ab1a8-1c9e-46ab-8d46-cc160d9e4d85 --revision 1 \
  --narration-fingerprint 4df8bcbfc3bd1e77 \
  --storyboard-execution d4ed943d-ffad-48ce-b299-374916219da2 \
  --caption-fingerprint aa51c70439e8e9e4
```

It verifies the following before writing anything:

- The saved script revision, its SHA-256, and the owner's recorded approval of that
  exact revision.
- The narration manifest and every segment's audio hash. This reuses the storyboard
  input loader.
- That the storyboard execution exists, completed, and was made for the same project,
  workflow, script revision, script hash and narration fingerprint/hash.
- That the caption track is intact (its fingerprint and the hashes of both output
  files), and was made for the same identity and the same segment audio hashes.
- That the storyboard, captions and narration all agree on total frames, and that
  scenes follow the narration segment order.

It then copies `narration.wav` into a temporary folder, checks the copy's SHA-256
against the manifest, writes `render-manifest.json`
(`studioflow.render-manifest.v1`), and swaps the folder into place. The original
production files are only read; the summary reports `originals_modified: false`. If
any check fails, it reports a clear error and the previous prepared folder is left
unchanged.

## Commands (from `renderer/`)

| Command | Purpose |
| --- | --- |
| `npm run studio` | Remotion Studio: full 2194-frame pilot timeline, frame-by-frame scrubbing |
| `npm run typecheck` | `tsc --noEmit` (strict, `noUncheckedIndexedAccess`) |
| `npm test` | Vitest: manifest validation, frame selection, Scene 01 motion, real prepared manifest (skipped if not prepared) |
| `npm run render:scene01` | Scene 01 preview, frames 0–97 inclusive, to `../data/renderer/out/pilot-scene-01-preview.mp4` |
| `npm run still:scene01` | Frame 60 still to `../data/renderer/out/pilot-scene-01-frame-060.png` |
| `npm run render:pilot-preview` | Full preview (mostly placeholders) to `../data/renderer/out/pilot-full-preview.mp4` |

In Studio, set the `showGuides` prop to `true` to overlay the storyboard safe areas.
This also marks caption words whose timing was estimated with a dotted underline. To
check a render:

```bash
ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate,nb_frames,duration \
  ../data/renderer/out/pilot-scene-01-preview.mp4
```

## Architecture

```text
data/ (saved, read-only) ──► studioflow_ai/render/prepare.py ──► renderer/public/prepared/current/
                                (verify identity + hashes)          render-manifest.json, narration.wav
                                                                              │
renderer/src/Root.tsx ── calculateMetadata: fetch + zod validate ◄────────────┘
        └── Pilot.tsx: <Audio>, one <Sequence> per storyboard scene, <Captions>, guides
              ├── scenes/Scene01Opening.tsx   (completed; pure motion in scene01Motion.ts)
              ├── scenes/PlaceholderScene.tsx (labeled preview for scenes 02–06)
              └── components/Captions.tsx, SafeAreaGuides.tsx
```

- **Data layer** (`src/data/`): `schema.ts` holds the zod schema and inferred
  TypeScript types. `timeline.ts` adds cross-field checks: contiguous scenes and
  beats, non-overlapping captions, caption text equal to its words, two lines at
  most, the palette matching the design tokens, and the caption area matching the
  safe area. It also does pure frame selection (scene, beat, caption, active word).
  An invalid manifest stops rendering with a readable error.
- **Design system** (`src/design/`): channel colors (background `#0B1220`, surface
  `#1E293B`, cyan `#22D3EE`, purple `#A78BFA`, amber `#F59E0B`, text `#F8FAFC`),
  typography, and Inter fonts loaded from `public/fonts/`. No runtime external font
  or image requests are made.
- **Frame-based scene selection:** every scene is a `<Sequence from={start_frame}
  durationInFrames={end-start}>`, so scene-local frames start at 0. Scene 01 covers
  global frames 0–97.
- **Scene 01** is original SVG, animated entirely in code from `useCurrentFrame()`.
  It shows a simplified printer frame drawn on, a print bed, a hotend whose nozzle
  sweeps along eased arcs to two candidate targets, a tapered cyan motion trail, a
  purple gantry rail, arrival rings, and the opening text "Where to move?" (taken
  from the storyboard beat). There are no stock images.
- **Captions:** the text is the approved caption text from captions.json, unchanged.
  The highlighted word is whichever word's start time has most recently passed.
  Off-white Inter 700, cyan active word, at most two lines, in the caption area
  x=72 y=1320 w=936 h=260.

## Licenses

- **Remotion** is source-available under the Remotion License, not OSI open source.
  It is free for individuals, for-profit organizations with up to 3 employees,
  non-profits and evaluation. Larger companies need a paid company license. Before
  monetized publication, the owner should confirm their status with
  https://www.remotion.dev/license and the license quiz.
- **Inter** (`@fontsource/inter` 5.3.1, Latin subset, weights 400/600/700) is under
  the SIL Open Font License 1.1. The license text and provenance are vendored in
  `renderer/public/fonts/`.
- All Scene 01 graphics are original code. No third-party media is used.

## Git exclusions

These are ignored: `renderer/node_modules/`, `renderer/out/`,
`renderer/public/prepared/` (manifest and audio copy), and all renders under
`data/renderer/out/` (`data/*` and `*.mp4`). Source, `package-lock.json` and the
small vendored font files are committed.

## Current limitations

- Only Scene 01 is final-quality animation. Scenes 02–06 are clearly labeled
  placeholders ("PREVIEW PLACEHOLDER · NOT FINAL ARTWORK"), built from storyboard
  metadata. The planned storyboard components are not implemented yet.
- The caption track is `partially_estimated`: 177 of 179 word timings were
  recognized and 2 are `partial_match` (approximate). The highlight follows them but
  does not treat them as exact, and guides mode marks them.
- Captions and storyboard are `unreviewed`. Narration is synthetic AI audio that
  needs disclosure review. Nothing is authorized for publication, and no publishing
  path exists.
- Scene transitions, sound design and background music are not implemented. Only the
  scene-01 exit fade exists.
- One prepared production at a time (`prepared/current`). Re-run preparation to switch
  productions.
- Rendering requires the one-time Chrome Headless Shell download.
