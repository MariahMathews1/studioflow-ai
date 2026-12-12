# Remotion renderer (Phases 4.1–4.2)

Phase 4.1 added an independent Remotion project in `renderer/` that previews the
pilot timeline in Remotion Studio. Phase 4.2 adds a reusable graphics library and a
storyboard component registry, and replaces the Scene 02 and Scene 03 placeholders
with animated scenes. Scenes 01–03 are now animated, scenes 04–06 remain labeled
placeholders, and narration audio and synchronized captions run throughout. This is
a development preview. Nothing here is reviewed, approved or authorized for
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
| `npm test` | Vitest: manifest validation, frame selection, motion/geometry utilities, component registry and bindings, scene geometry and route continuity, real prepared manifest (skipped if not prepared) |
| `npm run render:scene01` | Scene 01 preview, frames 0–97 inclusive, to `../data/renderer/out/pilot-scene-01-preview.mp4` |
| `npm run still:scene01` | Frame 60 still to `../data/renderer/out/pilot-scene-01-frame-060.png` |
| `npm run render:scenes01-03` | Scenes 01–03 preview, frames 0–739 inclusive, to `../data/renderer/out/pilot-scenes-01-03-preview.mp4` |
| `npm run render:pilot-preview` | Full preview (mostly placeholders) to `../data/renderer/out/pilot-full-preview.mp4` |

Any single frame can be rendered as a still, for example
`npx remotion still src/index.ts Pilot ../data/renderer/out/stills/f600.png --frame=600`.
In Studio, select the `Pilot` composition. The timeline shows one named sequence per
scene: scene-02 covers frames 98–418 and scene-03 covers frames 419–739. Use the
arrow keys to step one frame at a time. Set the `showGuides` prop to `true` to overlay the storyboard safe areas.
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
        └── Pilot.tsx: <Audio>, global <Backdrop>, one <Sequence> per storyboard scene,
            │            <Captions>, guides
            ├── storyboard/resolve.ts: bound composition, or placeholder with reasons
            ├── scenes/pilot/  Scene01Opening, Scene02Slicing, Scene03Toolpath
            │                  + scene0NConfig.ts geometry + compositions.ts bindings
            ├── scenes/PlaceholderScene.tsx (labeled preview for scenes 04–06)
            └── components/Captions.tsx, SafeAreaGuides.tsx

src/motion/      pure frame-based easing, progress, stagger, path and isometric geometry
src/graphics/    reusable SVG/HTML primitives (no pilot content)
src/storyboard/  component vocabulary + support status, registry, beat timing, bindings
```

### Graphics library and component registry (Phase 4.2)

The layers are kept separate on purpose:

1. **Motion utilities** (`src/motion/`, pure and unit-tested): `progress`, `stagger`,
   `envelope`, `wave` and easings; polyline length, walking and partial tracing,
   per-side route positions, isometric ellipse and slab paths, and a seeded
   pseudo-random generator. Every value is a function of the frame. There is no
   `Math.random` and no time-based state.
2. **Reusable primitives** (`src/graphics/`), configured entirely by props (geometry,
   labels, colours, progress values):

   | Primitive | Purpose |
   | --- | --- |
   | `Backdrop` | Channel vignette and drifting dot grid (global frame) |
   | `AnimatedText` | Spring word reveal, cyan emphasis word, amber underline (Scene 01's headline treatment) |
   | `IllustrationPanel` | Technical illustration container: surface, corner brackets, optional title and axis gizmo |
   | `CoordinateGrid`, `Axes` | Sweeping grid lines; X/Y axes with arrowheads and labels |
   | `Arrow` | Straight or curved connector that draws on, with an optional travelling pulse |
   | `DiagramNode` | Flow/diagram block (plain or generic software window) with label and custom content |
   | `MovingMarker` | Amber active-position marker with breathing halo and arrival burst |
   | `TracedPath` | Progressive path by length, glow, ghost preview and completion emphasis |
   | `IsoLathe`, `IsoSlab`, `LayerStack` | Isometric revolved wireframe with slice contours and cutting plane; slabs; a stack that builds and separates |
   | `InstructionMarks` | Rows of abstract instruction marks (dot + bars) with pending/active/done states |
   | `TechLabel` | Callout pill (neutral, cyan, amber, dashed "illustrative") |
   | `FilamentPrinter` | Generic simplified filament printer line art |
   | `GlowFilters`, `Canvas` | Namespaced glow filters; the 1080 × 1920 SVG layer |

3. **Component registry** (`src/storyboard/components.ts`, `registry.ts`). This
   mirrors the storyboard's ten `ComponentType` values; a test checks the list
   against `contracts.py`. Seven types are `implemented`, meaning reusable primitives
   exist: `animated_text`, `coordinate_grid`, `moving_object`, `path_tracing`,
   `layer_stack`, `technical_diagram` and `flow_diagram`. `code_snippet`,
   `motion_graph` and `labeled_mechanical_illustration` stay `planned`. The registry
   maps each implemented type to its React primitives and is type-checked against
   those statuses. "Implemented" does not mean any storyboard renders automatically.
   The storyboard carries no geometry, so each scene still needs a composition.
4. **Pilot compositions** (`src/scenes/pilot/`) contain all pilot-specific content:
   the model profile, poses, grid and corners live in `scene02Config.ts` and
   `scene03Config.ts`. Each composition reads beat windows from the manifest
   (`storyboard/beats.ts`) instead of hardcoding frames. Each is bound in
   `compositions.ts` to the pilot script ID, its scene ID, the exact beat component
   sequence and minimum beat lengths. `resolve.ts` renders a composition only when
   all of these match. Otherwise the scene falls back to the labeled placeholder,
   which states the reason. A regenerated storyboard therefore can never be shown
   with mismatched artwork.

### Scenes 02 and 03

- **Scene 02, frames 98–418 (beats 98–248, 249–336, 337–418):**
  - Beat 1: a generic filament printer draws on. An original wireframe vase-like
    model then scales into a digital viewport beside it, labelled "Common filament
    printer" and "Digital model".
  - Beat 2: the viewport moves into a flow. An arrow draws into a "Slicer" window,
    and a pulse travels along it. A cutting plane sweeps up the model, leaving amber
    slice contours, and a curved arrow leads to the emerging layer stack.
  - Beat 3: the stack (the same profile, so the same silhouette) separates into
    layers under the heading "Layer-by-layer instructions". Each layer lights amber
    in turn from the bottom, then turns cyan, together with a matching row of
    abstract instruction marks.
  - Layer count, proportions and shapes are symbolic. No dimensions, layer heights
    or printer capabilities are implied.
- **Scene 03, frames 419–739 (beats 419–509, 510–610, 611–681, 682–739):**
  - Beat 1: Scene 02's instruction marks reappear where they ended, gather, and
    recede as the "G-code" label resolves above a faint grid.
  - Beat 2: the label becomes the header. A grid and X/Y axes draw on, four
    unnumbered corner points appear in sequence, and a dashed "Illustrative route"
    tag appears.
  - Beat 3: an amber marker traces three sides of the square, leaving a cyan path.
  - Beat 4: the marker closes the final side without a jump (shared route timing).
    The square glows briefly and the corners pulse.
  - No commands or code are shown, so the route reads as an illustration rather
    than a program.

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
- All scene graphics (Scenes 01–03 and every primitive) are original, code-generated
  SVG. No third-party media, icons or stock images are used, and no new dependencies
  were added in Phase 4.2.

## Git exclusions

These are ignored: `renderer/node_modules/`, `renderer/out/`,
`renderer/public/prepared/` (manifest and audio copy), and all renders under
`data/renderer/out/` (`data/*` and `*.mp4`). Source, `package-lock.json` and the
small vendored font files are committed.

## Current limitations

- Scenes 01–03 are animated. Scenes 04–06 are clearly labeled placeholders
  ("PREVIEW PLACEHOLDER · NOT FINAL ARTWORK") built from storyboard metadata. They
  report whether primitives exist and why no composition applies.
  `code_snippet`, `motion_graph` and `labeled_mechanical_illustration` are not
  implemented yet.
- Compositions are hand-built for the pilot script. A new storyboard needs its own
  composition and geometry; only the primitives and the binding mechanism are
  generic. The Python `ComponentSpec.renderer_status` values stay `planned`, so the
  storyboard prompt and spec are unchanged. Renderer support lives in the
  TypeScript registry.
- The caption track is `partially_estimated`: 177 of 179 word timings were
  recognized and 2 are `partial_match` (approximate). The highlight follows them but
  does not treat them as exact, and guides mode marks them.
- Captions and storyboard are `unreviewed`. Narration is synthetic AI audio that
  needs disclosure review. Nothing is authorized for publication, and no publishing
  path exists.
- Scene changes are short fades through the shared backdrop, with continuity
  carried by matching positions (Scene 02's marks continue into Scene 03). There is
  no true crossfade or morph transition, sound design or background music.
- One prepared production at a time (`prepared/current`). Re-run preparation to switch
  productions.
- Rendering requires the one-time Chrome Headless Shell download.
