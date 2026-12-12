---
name: studioflow-remotion-development
description: StudioFlow house rules for changing the Remotion renderer, the visual composition catalog or the review tooling (animations, transitions, camera, typography, collision checks, contact sheets, narration timing). Use before editing renderer/src, studioflow_ai/visual or studioflow_ai/render, and before applying generic Remotion advice to this repository.
---

# StudioFlow Remotion development

This is a development skill for coding assistants. It is **not** a
production-agent prompt. Production agents learn only through the versioned
catalog, contracts and prompt rules in `studioflow_ai/visual/`, which are
reviewed and tested.

Order of precedence: `AGENTS.md` and the phase brief, then this skill, then
generic Remotion skills. The pinned official skills are `remotion-markup`,
`remotion-render` and `remotion-docs` (see `.claude/third-party-skills.lock.json`;
install with `.venv/bin/python -m scripts.dev_skills install`).

## Architecture you must keep

- **One contract, two validators.** Pydantic models in `studioflow_ai/visual/contracts.py`
  generate the Zod schema (`python -m scripts.export_visual_contracts`). Python
  `validation.py` and `renderer/src/composition/validate.ts` must agree. Never
  hand-edit `schema.generated.ts`.
- **Generic renderer.** Components are catalog entries rendered by
  `VisualCompositionView`. Never write production-specific React (no LiDAR or
  pilot scene code outside `scenes/pilot/`). A new capability is a catalog change
  plus a catalog version decision, with tests in both languages.
- **Timing has one authority.** Storyboard beat frames (narration-derived) set
  every scene and beat window. A change must never alter total duration or beat
  boundaries. `TransitionSeries.Transition` overlaps scenes and shortens the
  timeline, so do not use it. Express transitions inside the existing scene
  windows, or as overlays that do not change duration.
- **Captions are separate.** Captions render above the visual layer in the
  reserved caption area. Camera moves and effects apply to the visual layer only.

## Generic Remotion advice that does not apply here

| Upstream advice | StudioFlow rule |
| --- | --- |
| `npx remotion add`, `npx remotion upgrade`, `npx skills update` | Remotion is pinned to 4.0.549 and React to 19.3.1. Add or upgrade nothing without explicit approval and a decision record. |
| Google Fonts | Fonts are local only (Inter via `@remotion/fonts` and `staticFile`). There are no network fetches at render time. |
| `Interactive.*` wrappers, Studio-editable inline keyframes | Compositions are data. Editing happens through review revisions (`scripts.review_edit`), not Studio. |
| Open Studio automatically | Do not start long-running Studio unless asked. |
| `npx remotion render` ad hoc, `--license-key`, license checkout | Render only through documented commands (`docs/PRODUCTION_RENDERING.md`) into ignored `data/renderer/out/`. Never handle keys or purchases. |
| `@remotion/layout-utils` `measureText` / `fitText` | Not installed. Text fit uses `text_fit.py` and catalog `TEXT_METRICS`, mirrored in TypeScript. Change both together. |
| `@remotion/effects`, light leaks, motion blur | No new packages. Prefer restraint: motion must explain a mechanism. |

## Rules that do apply (already followed; keep them)

- Drive all motion from `useCurrentFrame()` and `interpolate()`, clamped. No CSS
  transitions or animations, no `Math.random`, `Date.now`, timers or refs that
  carry state across frames. Frames render in parallel, so every frame must be
  a pure function of its frame number. Use the seeded sequence in
  `motion/geometry.ts`.
- Keep `useCurrentFrame()` in the smallest component that needs it.
- Use the easing vocabulary from the contract (`motion/easing.ts`). Do not
  invent easings in components.
- Load data in `calculateMetadata` from local static files only.

## Review and verification workflow

- Render stills before videos: `scripts.prepare_production frames --scene/--beat/--frames`.
- Look at the whole film, not only selected stills. Use contact sheets and
  before/after comparisons, and check beginnings, midpoints and settle points
  of every motion.
- Treat review findings, including your own, as claims until a rendered frame
  confirms them. Verify that a reported defect exists before fixing it.
- Before claiming a render is correct, run `verify` (probe, frames, audio
  content). Before mastering, run the spot check (PSNR at least 30 dB). Never
  overwrite historical productions, revisions or masters.

## Practices for planned work (Phase 5.6B backlog)

See `docs/SKILLS_EVALUATION.md` for the reasoning and acceptance criteria. In
short:

- **Transitions:** keep the total duration fixed. A crossfade uses frames inside
  the outgoing and incoming scene windows, and the next scene's first motion
  starts within about 6 frames of the cut.
- **Camera:** a camera is keyed per scene. Within a scene it moves in one
  direction (zoom never reverses), with bounded zoom and eased moves. Every
  text box must stay inside the safe area at every keyframe.
- **Continuity:** a recurring object keeps its label, colour role and screen
  side across scenes. A system that continues across a cut continues its own
  time rather than restarting.
- **Typography:** use the contract type scale (display, heading, body). Every
  text gets a readable hold after its reveal. Label things next to the object,
  not in legends.
- **Collision checks:** decide presence by animation windows (entrance start
  to exit end), not whole beats. Measure, do not guess.
- **Pacing:** a visual reveal lands within a few frames of the narrated word
  (captions carry word timings). Never park a finished scene waiting for the
  narration to end.
