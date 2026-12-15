# Remotion development skills evaluation (Phase 5.6A)

**Evaluated:** 2026-12-12. Three skill repositories were cloned read-only into
a scratch folder and inspected at the commits below.

**Nothing was executed:** no third-party script, installer, `npx`/`bunx`
command, test or build. Git ran with hooks disabled. No paid API calls, no
video generation, and no changes to either published video.

## Summary

| Repository | Commit (pinned) | Licence | Verdict |
| --- | --- | --- | --- |
| [remotion-dev/skills](https://github.com/remotion-dev/skills) | `95b307d6c8b2de01548b5c8f8a1e396c18c83bbd` (2026-12-07, version 4.0.549) | Remotion License (source-available) | **Adopted, local-only:** `remotion-markup` (without its nested `remotion-maps` copy), `remotion-render`, `remotion-docs`. Markdown only, digest-locked, not committed. Other skills rejected. |
| [calesthio/generative-media-skills](https://github.com/calesthio/generative-media-skills) | `8c85352d5d75d4dcbe58480bd138e37b9742bab1` (2026-07-14) | MIT | **Reference only.** Its craft principles are distilled into the practices and backlog below. Not installed. |
| [diko0071/remotion-video-skills](https://github.com/diko0071/remotion-video-skills) | `34dbc3b5e7c0841025b11aa27574fb5d6fd866be` (2026-10-06) | MIT (with caveats) | **Rejected as a dependency.** Its review-tooling and camera ideas are recorded for reimplementation. No code copied. |

**Integrated at the repository level:**

- **`.claude/skills/studioflow-remotion-development/SKILL.md`.** Our own house
  rules, committed. It sets precedence, the architecture invariants, which
  upstream advice does not apply, the review workflow and the practices for
  planned work.
- **`.claude/third-party-skills.lock.json`.** Pins the source commit, licence
  note, redistribution decision and a SHA-256 digest of each adopted skill.
- **`scripts/dev_skills.py`.** Its `install` and `verify` commands copy only
  locked Markdown into ignored `.claude/skills/remotion-*/` folders, refuse any
  digest or commit mismatch, and never overwrite a modified install. It is
  covered by `tests/test_dev_skills.py`.

## Environment compatibility

The local environment is Remotion 4.0.549, React 19.3.1, TypeScript 5.9.3,
Node 22 and Apple Silicon (arm64).

| | remotion-dev/skills | calesthio | diko0071 |
| --- | --- | --- | --- |
| Remotion version | 4.0.549, an exact match | Version-agnostic prose; says "verify current API" | Pins 4.0.503 and vendors the official skills at 4.0.512 (stale APIs) |
| Runtime needs | None: Markdown. Upstream installers are `npx remotion skills add`, `npx skills add` or `gh skill install` | Markdown, plus optional standard-library Python helpers | bun ≥ 1.2, Google Fonts at bundle time, numpy/Pillow, ElevenLabs/Anthropic/OpenAI keys for its pipeline |
| Node 22 / arm64 | No conflict (no code) | No conflict (not run) | Not tested: it would need bun and its own dependency tree |
| Maintenance | 104 commits from 2026-01-19 to 2026-12-07; generated mirror of `remotion-dev/remotion/packages/skills`; 9.2k stars, 30 open issues | 11 commits from 2026-07-10 to 2026-07-14; 279 stars; inactive for 5 months | 2 commits (2026-09-06 and 2026-10-06); 9 stars; built for one company's product videos |

### Licensing and redistribution

- **remotion-dev/skills.** The repository has no LICENSE file (GitHub reports
  `NOASSERTION`). It mirrors `packages/skills` of `remotion-dev/remotion`, whose
  `LICENSE.md` applies.
  - **Free use.** The licence is free for individuals, for-profit companies
    with up to 3 employees, non-profits and evaluation, including commercial
    video creation. Larger companies need a paid company licence.
  - **Redistribution.** The licence grants use and modification, but not
    redistribution of copies.
  - **Decision.** This repository is **public**, so the skills are **not
    committed**. They are installed locally and pinned by digest.
  - **Re-check.** The licence summary also covers Remotion itself (see
    [RENDERER.md](RENDERER.md)), so re-check it if the channel's business
    changes size. The licence also announces changes for Remotion 5.0.
- **calesthio.** MIT, so copying with the notice is permitted. Nothing is
  copied; ideas are paraphrased with attribution here.
- **diko0071.** The repository is labelled MIT, but its `.claude/skills/`
  folder is a verbatim copy of Remotion-licensed skills. It also commits logos
  and UI kits of third-party products. Its licence label therefore does not
  cover everything in it. **Do not copy from it.**

### What was inspected

- **remotion-dev/skills:** all `SKILL.md` files, plus `remotion-markup`
  (timing, transitions, sequencing, multi-scene, measuring text, fonts),
  `remotion-render`, `remotion-captions`, `remotion-docs`, `remotion-upgrade`
  and `remotion-license`.
  - Its maintenance scripts (`scripts/*.ts`) only sync and validate READMEs.
    They were not run.
  - Nested map assets contain `.mjs`/`.ts` code, which is excluded from the
    local install.
- **calesthio:** README, METHODOLOGY, SKILL_INDEX and the full skills for
  `remotion-video-composition` and `educational-animation-production`
  (including its `EVAL.md` rubric). Also the relevant parts of
  `motion-graphics-direction`, `title-kinetic-typography`,
  `generated-media-qa`, `asset-continuity-management` and
  `social-short-production`.
  - The nine helper scripts and `tools/package_skill.py` were read for imports
    and side effects: standard library only, and two use `http` only to
    validate URL strings. They were not run.
- **diko0071:** README, `package.json`, `.env.example` and the vendored-skills
  note. Also the `CLAUDE.md` sections on continuity, jitter, transitions,
  verification and camera; `scripts/contact-sheet.mjs`, `jump-check.mjs`,
  `frame-diff.mjs` and `frame-score.py`; `src/core/stage/keyed-camera.ts`,
  `beat.ts` and `measure.ts`; and `src/validation/`. None of it was run.

## Development skills versus runtime instructions

| | Development skills | Production-agent runtime instructions |
| --- | --- | --- |
| Reader | Claude Code or Codex editing this repository | `VisualCompositionAgent` / scene agent generating a composition |
| Lives in | `.claude/skills/`, `AGENTS.md`, docs | `studioflow_ai/visual/agent.py` / `scene_agent.py` prompt rules, the catalog, contracts and validators |
| Changes by | A reviewed commit | A versioned, tested catalog or prompt change. Spending and replay implications are recorded |
| Third-party text | Allowed locally when pinned and licence-checked | **Never** pasted in. Only specific, reworded rules, each tied to a validator or test, may enter |

Upstream skills address an agent writing free-form React. StudioFlow's
production agents write **JSON against a closed catalog**, so most upstream
advice (components, Studio, packages) does not apply to them. What transfers is
editorial: pacing, hierarchy and restraint, expressed as validator warnings and
short prompt rules.

## What StudioFlow already implements

An audit of `renderer/src` on 2026-12-12 found:

- no CSS transitions or animations;
- no `Math.random`, `Date.now`, timers, `useRef` or `useState`;
- a seeded deterministic sequence (`motion/geometry.ts`);
- local Inter via `@remotion/fonts` and `staticFile`;
- manifest loading in `calculateMetadata` from a local static file;
- scenes placed by `<Sequence>` from storyboard frames.

| Upstream recommendation | StudioFlow |
| --- | --- |
| Frame-driven `interpolate`, clamped, explicit easing; no CSS animation; deterministic randomness | Yes (see the audit above; contract easing vocabulary) |
| Schema-validated, JSON-serialisable props; fail before rendering | Pydantic contracts generate Zod; two validators; `calculateMetadata` validation |
| Timing derived from data, not hard-coded | Storyboard beat frames are the single timing authority (ADR-062) |
| Safe areas and a caption-reserved area | Catalog `content_safe_area`; `caption_safe_area_violation` check |
| Measure text, fit text | Deterministic metrics (`text_fit.py`, ADR-060), mirrored in TypeScript |
| Asset custody, provenance ledger, checksums | Prepared manifests, revision chains, production-package checksums |
| Stills before full renders; contact sheets; before/after comparisons | `prepare_production frames`, per-scene contact sheets, comparisons (5.5C) |
| Verify render properties and audio | `verify` (probe, decoded frames, audio content), spot check, mastering re-verification (5.5D) |
| Captions reviewed, safe, readable | Word-timed captions with estimated-timing labels; review gates |
| Loudness targets recorded as assumptions | LogicFrame house targets, documented as channel targets, not platform rules |
| AI disclosure and provenance | Disclosure line, checklist and readiness gates; publication is never automated |
| Mark simplifications ("not to scale", "illustrative") | `illustrative_label`, qualification tags enforced by review editing |

## Gaps (capabilities StudioFlow lacks)

1. **Transitions.** Storyboards request `crossfade`, `slide_up` and others,
   but every scene hard-cuts. Each one raises an
   `unsupported_visual_requirement` warning (16 in LiDAR).
2. **Camera zoom and pan.** Storyboard beats can ask for `camera_pan` and
   `camera_zoom`, but the catalog has no camera.
3. **Time-precise collision checks.** Presence is judged per beat. In LiDAR,
   all 3 `possible_text_collision` warnings were exiting and entering texts
   sharing a beat without overlapping on screen.
4. **Automated motion QA.** Mid-motion jumps, flashing and static scene starts
   are found only by watching.
5. **Whole-film review map.** Contact sheets are per scene; there is no single
   numbered map of the film.
6. **Narration-driven pacing checks.** Captions carry word timings, but
   nothing checks that a reveal lands near the narrated word, or that a
   finished scene is not parked.
7. **Readable-hold and hierarchy checks.** Text has a style but no minimum
   hold.
8. **Continuity checks.** Recurring labels, colours and screen sides across
   scenes are only partly checked (`visual_continuity_inconsistency`).

## Adopted, rejected and deferred

**Adopted (development, local, pinned):** `remotion-markup` without its
`remotion-maps` copy, `remotion-render` and `remotion-docs`. These are current
API references for 4.0.549. Our skill overrides them where they conflict.

**Rejected:**

| Item | Reason |
| --- | --- |
| `remotion-best-practices` router | It routes to the create, studio, saas, license checkout and upgrade skills, which conflict with pinned versions, the no-purchase rule and our data-driven renderer |
| `remotion-upgrade`, `npx remotion add` | Would change pinned dependencies |
| `remotion-license` | Includes MCP checkout and team management (purchases); licensing is documented in RENDERER.md |
| `remotion-create`, `remotion-studio`, `remotion-interactivity`, `remotion-elements`, `remotion-saas`, `remotion-maps`, `remotion-multimedia` | Not applicable: we create no new projects and don't edit in Studio. They would also add third-party components and maps, which need new packages |
| `remotion-captions` | Our captions use their own word-timed contract and review rules; its "open Studio" and transcription advice conflicts |
| `TransitionSeries.Transition` | It shortens the timeline and breaks narration timing. Use in-window transitions instead (backlog B6) |
| `@remotion/layout-utils`, `@remotion/effects`, `@remotion/transitions`, Google Fonts | New dependencies or network fetches at render time; no demonstrated need |
| diko0071 as a dependency or vendored source | Licence ambiguity (vendored Remotion-licensed text, third-party logos), bun-based toolchain, Remotion 4.0.503, paid-API pipeline (music, AI review), single-company scope |
| AI review of contact sheets (diko0071 `validate`) | Paid API. Its own notes say reviewer findings are claims needing frame proof. Reconsider only under a separately authorised budget |
| Injecting any skill file into production prompts | Constraint. Only reworded, test-backed rules may enter |

**Deferred:**

| Item | Reason |
| --- | --- |
| Installing calesthio craft skills for development (`educational-animation-production`, `motion-graphics-direction`, `title-kinetic-typography`) | They are useful, but long, generic and partly provider-oriented. Their distilled practices are below; revisit if a design-review phase needs them in full. MIT, so vendoring with the notice would be allowed |
| calesthio helper scripts (loudness, captions, manifest, QA normaliser) | StudioFlow already has tested equivalents (mastering, caption contracts, package checksums) |
| `gh skill install` | Preview feature. Our installer uses plain git plus a digest lock, so the pin is verifiable |
| Remotion render telemetry and `--license-key` (mentioned in `remotion-render`) | Confirm the free-license behaviour of 4.0.549 renders against the official docs (backlog B0) |

## Practices for future improvements

The sources are cited as **[R]** remotion-dev/skills, **[C]** calesthio and
**[D]** diko0071. They are restated here as StudioFlow rules.

- **Frame-based animation**
  - Animate with clamped `interpolate` over explicit frame windows. **[R]**
  - Prefer ease-out entrances with no bounce for labels, and a calm hold before
    the exit. **[C]**
  - Scale animations look wrong when interpolated linearly. Upstream offers
    `output: 'perceptual-scale'`; we can apply the same idea with a
    log-space mix in `motion/easing.ts`. **[R]**
  - Every frame must be a pure function of its frame number. Never stabilise
    with cross-frame refs, because parallel render workers disagree. **[D]**
- **Scene transitions**
  - A transition must be motivated: conceptual, spatial or rhythmic. A
    straight cut is often best for dense information. **[C]**
  - Never overlap scenes in a way that changes duration. **[R]** shows
    `TransitionSeries.Transition` shortens the timeline. Use a short in-window
    crossfade, or an overlay at the cut.
  - The next scene's first motion starts within about 6 frames of the cut,
    because a cut into a still frame reads as a freeze. **[D]**
  - Content that is already established may begin partly revealed, so the
    first frames are not near-empty. **[D]**
- **Camera zoom and pan**
  - Key the camera per scene: `{at, zoom, x, y}` keyframes with easing. **[D]**
  - Within a scene the camera moves one way: zoom never reverses and the
    vertical framing never backtracks. **[D]**
  - Establish the whole before zooming into parts. **[C]**
  - Avoid fast zoom loops and shake for motion comfort. **[C]**
  - Point the camera at containers of stable size, not at text that changes.
    **[D]**
  - The camera applies to the visual layer; captions stay fixed.
- **Visual continuity**
  - Keep spatial consistency: if input starts on the left, it stays on the
    left. Reserve colour for meaning and never rely on colour alone. **[C]**
  - A recurring object keeps its label, colour role and side across scenes.
  - A system that continues across a cut continues its time rather than
    restarting. Prefer one owner for a continuing layer over matched
    constants in two scenes. **[D]**
- **Typography and visual hierarchy**
  - Use a type scale with defined roles (title, label, annotation, source
    note). **[C]**
  - Keep lines short, and treat line breaks as editorial decisions. **[C]**
  - Every critical phrase gets a readable hold after its reveal, and the hold
    is the most common failure. **[C]**
  - Label next to the object rather than in a legend. **[C]**
  - Use one main idea per scene, and do not duplicate the narration as
    on-screen paragraphs. **[C]**
- **Contact-sheet quality review**
  - Review the whole film as one numbered map, then zoom into stills. **[D]**
  - Sample scene starts, transition midpoints, settle points and
    caption-heavy frames. **[C]**
  - Treat findings, human or automated, as claims verified against rendered
    frames. **[D]**
  - Compare before and after side by side. This is already done in 5.5C.
- **Collision detection**
  - Decide presence by animation windows (entrance start to exit end), not by
    whole beats.
  - Measure, do not estimate. Where heuristics remain, they stay advisory.
    **[D]**
- **Reusable graphics**
  - Put reusable layout primitives in components and keep one-off decisions in
    data. **[C]**
  - Promote a block to the kit only when a second production needs it, so it
    is never edited per video. **[D]** This matches our closed-catalog
    approach.
  - Build entrances into the reusable component so every use inherits them.
    **[D]**
- **Narration-driven pacing**
  - Time each visual event to the narration that describes it (temporal
    contiguity). Pause around new diagrams, formulas and terms. **[C]**
  - Cut on the last action; narration may flow over a cut, and a finished
    scene must not idle waiting for the narration to end. **[D]** StudioFlow
    keeps storyboard timing, so apply this within beats: complete the action,
    then hold briefly rather than parking for seconds.
  - Reveal formulas progressively: situation, then quantities, equation and
    interpretation. **[C]** LiDAR Scene 04 already follows this order.

## Phase 5.6B prioritized backlog

Complexity is S (≤ 1 day), M (2–4 days) or L (≥ 1 week). Every item keeps
the following:

- Pydantic/Zod contracts and the generic renderer;
- storyboard timing authority;
- no new dependencies;
- both published videos untouched;
- historical artifacts byte-identical.

| # | Item | Benefit | Complexity | Acceptance criteria |
| --- | --- | --- | --- | --- |
| B0 | Confirm Remotion render licensing and telemetry for 4.0.549 | Removes a compliance unknown before more renders | S | The official docs are read and dated in RENDERER.md, recording whether `--license-key=free-license` or `--is-production` is needed. No code change unless required |
| B1 | Time-precise collision warnings (presence by animation window) | Removes false `possible_text_collision` warnings; reviewer trust | S–M | LiDAR's 3 known false positives disappear, a synthetic real overlap is still flagged, the Python and TS expectations agree, and the warnings stay advisory |
| B2 | Motion QA report: mid-motion jumps, flashing and static scene starts, from decoded frames (standard library plus FFmpeg rawvideo) | Catches jitter and photosensitivity risks automatically | M | Synthetic MP4s: an injected jump and a three-flashes-per-second sequence are flagged, while hard cuts and smooth motion are not. Runs on the LiDAR review and master with results documented. Advisory, never mutates |
| B3 | Whole-film contact sheet with frame, scene and beat labels in `prepare_production frames` | A faster, more complete review surface | S | One PNG per production, at most 64 tiles, each labelled; deterministic; written only under `data/renderer/out/…`; existing outputs never overwritten |
| B4 | Narration-pacing warnings: `reveal_far_from_mention` and `parked_scene` from caption word timings | Tighter sync, less dead air | M | Computed for the LiDAR revision and listed in review; synthetic cases flagged; advisory; no timing changes |
| B5 | Readable-hold and hierarchy warnings (minimum hold per text, from word count; maximum simultaneous text blocks) | Readability on phones | S–M | Thresholds documented as heuristics, with tests for pass and fail; LiDAR results recorded |
| B6 | In-window scene transitions (`crossfade`, then `slide_up`) as catalog 1.1 | Removes the hard-cut limitation (LiDAR issue 6) | L | Total duration and all beat boundaries unchanged; v1.0 compositions still validate and render identically; both validators updated; boundary frames reviewed; `unsupported_visual_requirement` no longer raised for supported transitions; pilot untouched |
| B7 | Scene camera (keyed zoom and pan, one direction, bounded, eased) as catalog 1.1 or 1.2 | Spatial storytelling (establish, then focus); storyboard `camera_*` beats | L | Captions unaffected; all text inside the safe area at every keyframe (validator); zoom between 1.0 and 2.5; no reversal within a scene; renders deterministic; v1 compositions unchanged |
| B8 | Continuity warnings across scenes (recurring label text, colour role, side) | Fewer cross-scene inconsistencies (e.g. "Wall" in Scenes 02 and 06) | M | Synthetic inconsistencies flagged; LiDAR results recorded; advisory |
| B9 | Short, reworded prompt rules for the scene agent covering pacing, hierarchy, one idea per scene and labels next to objects | Better first drafts without third-party text in prompts | S–M | Rules tied to B1/B4/B5/B8 checks; prompt version bumped; no paid calls in tests (mock provider); replay compatibility documented |
| B10 | Kit-promotion policy document | Keeps the catalog generic | S | Decision recorded (ADR) |

**Recommended order:**

1. B0, B1, B3 (quick wins, no contract change);
2. B2, B4, B5 (review automation, advisory);
3. B8, B9;
4. B6, then B7 (catalog changes, each with its own approval).

## Notes for the owner

- **Platform labels.** The calesthio `social-short-production` skill, which
  its authors verified on 2026-07-09, summarises TikTok's
  [AI-generated content page](https://support.tiktok.com/en/using-tiktok/creating-videos/ai-generated-content)
  as requiring labels on realistic AI-generated images, **audio** or video.
  StudioFlow's 5.5D check could not load that page. Confirm the current rule
  directly before future posts. This is a third-party summary, not verified
  here.
- **Remotion licensing.** Remotion's licence is free for individuals and
  companies with up to 3 employees. If LogicFrame becomes a larger company, a
  company licence is required.

## Maintenance

- **Install or verify:**
  `.venv/bin/python -m scripts.dev_skills install` clones the locked commit
  with hooks disabled, and `--source <checkout>` uses an existing checkout.
  `.venv/bin/python -m scripts.dev_skills verify` checks the installed copies.
- **Upgrading.** When Remotion is upgraded with approval, review the upstream
  diff at the new commit before relocking. Update the commit, version and
  digests, and re-review the conflicts table in the StudioFlow skill.

## Stabilization update — 2026-12-15

The gaps and backlog above describe the evaluation baseline. Phase 5.6B.1 now
implements the Python portion of B1, B2 and paginated B3. B0's pinned-version
review is recorded in [RENDERER.md](RENDERER.md#b0-licensing-and-telemetry-review-2026-12-15).
See [QUALITY_DIAGNOSTICS.md](QUALITY_DIAGNOSTICS.md) for verification and limits.
B1 advisory warning parity in TypeScript remains open; structural validators were
not changed. B3 deliberately supports multiple pages (default 36 tiles/page),
not the initial single-image/64-tile proposal. B2 static-start/pacing coverage is
limited: current checks detect abrupt entrances and frame spikes, not all freezes.

Remaining Phase 5.6B.2: B4 narration pacing, B5 readable holds/hierarchy, B8
continuity, B9 tested/versioned prompt rules, and B10 kit-promotion policy.
Remaining Phase 5.6B.3: B6 transitions and B7 camera, each requiring a versioned
catalog decision. Neither phase is implemented or authorized by stabilization.

## Phase 5.6B.2 implementation update

B4/B5/B8/B9 are implemented as advisory Python creative diagnostics and original,
versioned scene guidance. See [CREATIVE_QUALITY.md](CREATIVE_QUALITY.md) for actual
LiDAR findings, missing continuity metadata, thresholds, tests and limitations.
Earlier backlog/status tables are historical evaluation records. B10 remains
deferred; B6/B7 remain Phase 5.6B.3. No third-party prompt text was copied.
