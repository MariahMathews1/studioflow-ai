# StoryboardAgent — Phase 3.2

StoryboardAgent is StudioFlow's fourth specialized worker. It turns an owner-approved
saved script, its research brief, and the measured Phase 3.1 narration into a
structured visual production plan for later rendering. It makes **one** provider
call through the existing `AIProvider` interface. Software validates every
reference and computes every time. The model never chooses frames or seconds.

During implementation, no paid request was made and no narration was regenerated.
The owner runs the live request.

## Architecture

```
saved workflow (workspace.sqlite3) ─┐
approval record (data/approvals)    ├─ load_inputs: exact IDs, script SHA-256,
narration.json + WAV hashes        ─┘   approval ↔ manifest, segment text equality
                │
                ▼
StoryboardRequest ─► build_prompt (no times) ─► AIProvider.generate (1 call)
                                                       │
                     parse_structured_response(StoryboardDraft)
                                                       │
            timing.assemble_storyboard (deterministic) ◄┘
            scene windows · cue → beat frames · claim scoping · contract checks
                │
                ▼
StoryboardResult ─► data/storyboards/<project>/<script>/r<rev>/<narration fp>/<execution>/
```

Code lives in `studioflow_ai/storyboard/`:

| Module | Role |
| --- | --- |
| `contracts.py` | ChannelStyle, component vocabulary, StoryboardDraft (model output), Storyboard/Scene/Beat (timed), StoryboardResult |
| `timing.py` | Deterministic scene windows, cue-based beat timing, rule codes, review flags |
| `agent.py` | StoryboardRequest identity checks, prompt payload, one call, safe errors |
| `service.py` | Verified input loading, execution/failure/result records, mock draft, summaries |
| `agents/prompts.py` | `STORYBOARD_SYSTEM_INSTRUCTIONS` (kept separate from task JSON) |

The agent lives outside `agents/` only to avoid an import cycle: narration imports
storage, storage imports workflows, and workflows import agents. It uses the same
pattern as the other workers: validate the request, make one `generate` call, parse
with `parse_structured_response`, validate deterministically, and raise
`InvalidResponseError` with fixed issue codes.

## Schema

**StoryboardDraft** is what the model returns. Its strict JSON schema contains no
time fields.
- `title`, `visual_summary`
- `scenes[]`: exactly one per narration segment, in order. Each scene has
  `segment_id`, `visual_description`, `layout`, `transition_in`, `claim_ids`, and
  1–6 `beats[]`.
- Each beat has:
  - `narration_cue`: a verbatim phrase from the segment
  - `component`, `animation`, `visual_description`
  - `on_screen_text`: at most 3 items, each at most 42 characters
  - `graphic_elements[]` (`kind`, `label`, `color_role`): at most 8
  - `motion`
  - `is_illustrative_example`
  - `claim_ids`
  - `asset_requirements[]` (`description`, `kind`, `origin: create_original`)

**Storyboard** is the timed artifact. It adds:
- Identity: `id`, project/workflow/script/revision, `script_sha256`,
  `narration_fingerprint`, `narration_sha256`, `narration_duration_seconds`.
- Video: `fps` (30), `total_frames`, `style`.
- Timeline: `scene_id`, scene and beat sequence orders, narration
  start/end, start/end frame and seconds, and `beat_id`.
- `timing_basis`.

**StoryboardResult** is the saved file. It wraps the storyboard with:
- `execution_id`, `generated_at`
- Provenance: `provider`, `model`, `request_id`, `usage`, simulation and synthetic labels
- `spending_ledger_path`
- `review_flags`, `component_renderer_status`
- Fixed statuses: `review_status: unreviewed`, `visual_fact_check_status: not_fact_checked`,
  `publication_status: not_authorized`
- `notice`

Enumerations:
- **Animations:** fade_in, slide_in, scale_in, draw_on, trace_path, move_along_path,
  stack_build, highlight, typewriter, morph, camera_pan, camera_zoom.
- **Layouts:** centered, full_frame_diagram, visual_top_text_bottom, split_vertical, grid_focus.
- **Transitions:** none, cut, crossfade, slide_up, slide_left, zoom_through, morph.
- **Graphic kinds:** axis, grid, point, arrow, path, label, layer, nozzle, print_bed,
  motor, belt, box, curve, code_line, icon.
- **Color roles:** primary, secondary, accent, text, muted.

## Timing (deterministic)

1. **Scene windows.** Each scene covers one measured segment *plus the pause after
   it*. Scene *n* starts at `round(segment_n.start × 30)` and ends where the next
   scene starts. The last scene ends at `ceil(duration × 30)`. For the pilot, the six
   scenes tile frames 0 → **2194** (73.133 s ≥ 73.125 s of audio) with no gaps or
   overlaps. The inputs are checked first. Speech must start at 0, every pause must
   equal the recorded `pause_seconds` (±10 ms), and the last segment must end at the
   measured total.
2. **Beats.** The first beat starts with its scene. A later beat starts at
   `segment.start + speech_duration × (cue word index / segment words)`, snapped to a
   frame. Cues must appear verbatim and in order. Every beat must last at least 12
   frames (0.4 s). This is a word-proportional estimate within measured audio, not
   forced alignment.
3. **Contract checks.** Scenes and beats must be contiguous and consecutively
   identified. The scenes must end exactly at `total_frames`, and the timeline must
   cover the full audio.

Rule codes reported by `InvalidResponseError` include:
`scene_count_must_match_narration_segments`, `scene_segment_order_mismatch`,
`scene_claim_not_cited_by_segment`, `beat_claim_not_cited_by_scene`,
`narration_cue_not_found_in_order`, `beat_shorter_than_minimum`, and
`narration_pauses_inconsistent`.

## Accuracy safeguards

- The instructions forbid visuals, labels or text that add claims beyond the
  narration and its cited research. Example values must be marked
  `is_illustrative_example`.
- A scene can cite only its segment's `claim_ids`, and a beat can cite only its
  scene's.
- `review_flags` lists every on-screen text item or graphic label whose words appear
  in neither the segment narration nor the scene's cited claims. It also lists every
  illustrative example. The flags help human review. They are not verdicts.
- Assets must be original (`create_original`). No third-party footage, logos or likenesses.

## Channel style (`ChannelStyle`)

1080 × 1920, 30 FPS. Colors: background `#0B1220`, primary cyan `#22D3EE`, secondary
purple `#A78BFA`, accent amber `#F59E0B`, text `#F8FAFC`, plus a muted `#64748B` for
grids. Typography: planned Inter, 84 px headings, 56 px body, 44 px minimum, at most
3 text lines per beat. Areas:
- content-safe area y 220–1280
- **caption reservation** y 1320–1580
- the bottom 340 px left clear for the platform interface

The validators check that the areas fit the frame and don't overlap.

## Component vocabulary

animated_text, coordinate_grid, moving_object, path_tracing, layer_stack,
technical_diagram, flow_diagram, code_snippet, motion_graph,
labeled_mechanical_illustration. Each has a purpose and expected props.
**All are `renderer_status: planned`; `IMPLEMENTED_COMPONENTS` is empty.** No
renderer exists yet. Each saved result records the status of every component it uses.

## Spending and execution trace

- **Live request:** `OpenAIProvider` with `max_output_tokens` 8192 and zero
  retries. The existing ledger is opened with `BudgetLimits(max_calls_per_workflow=1)`,
  so the $5 monthly and $0.50 per-scope limits are kept, and the budget scope is a
  new **execution_id**. The ledger reserves before the call and settles afterwards.
  Existing history is never modified.
- **execution.json** is written *before* the request. It records the execution,
  project, workflow, script, narration fingerprint and hash, model, and ledger path,
  so even an interrupted paid request stays traceable. The directory then gets
  either `storyboard.json` or `failure.json`: a fixed error, safe issue codes, no
  model output, and a note that any reservation remains in the ledger.
- **Repeat protection:** if any live execution already exists for this narration,
  `generate --live` refuses unless `--allow-another` is given.
- **Dry-run cost:** for the pilot, about 20.3k estimated input tokens and up to 8,192
  output tokens, so **≤ $0.061** at the configured gpt-6.1-terra pricing. This is a
  conservative estimate, not an invoice.

## Commands (pilot)

```sh
# Dry-run: no key, network, writes, or ledger access
python -m scripts.storyboard plan \
  --workflow-id 66639639-c0f3-47d9-b8dc-2c38de026d6d \
  --script-id 004ab1a8-1c9e-46ab-8d46-cc160d9e4d85 --revision 1 \
  --narration-fingerprint 4df8bcbfc3bd1e77

# Mock demonstration (MockAIProvider); saves under data/demos/storyboards/
python -m scripts.storyboard demo \
  --workflow-id 66639639-c0f3-47d9-b8dc-2c38de026d6d \
  --script-id 004ab1a8-1c9e-46ab-8d46-cc160d9e4d85 --revision 1 \
  --narration-fingerprint 4df8bcbfc3bd1e77

# ONE paid, ledger-reserved request
python -m scripts.storyboard generate \
  --workflow-id 66639639-c0f3-47d9-b8dc-2c38de026d6d \
  --script-id 004ab1a8-1c9e-46ab-8d46-cc160d9e4d85 --revision 1 \
  --narration-fingerprint 4df8bcbfc3bd1e77 \
  --provider openai --live

# Inspect executions and the latest storyboard (add --full for complete JSON)
python -m scripts.storyboard show \
  --workflow-id 66639639-c0f3-47d9-b8dc-2c38de026d6d \
  --script-id 004ab1a8-1c9e-46ab-8d46-cc160d9e4d85 --revision 1 \
  --narration-fingerprint 4df8bcbfc3bd1e77
python -m scripts.storyboard show --file data/demos/storyboards/<execution>/storyboard.json
```

`generate` without `--live` performs the same dry-run as `plan`. A live run reads
`OPENAI_API_KEY` from the environment, exactly like the Phase 2.9 production command.

## Example (hand-written draft timed by the real timing code)

This example is not model output. A hand-written scene-03 draft was run through
`assemble_storyboard` against the real pilot narration. Asset lists are trimmed here.

```json
{
  "scene_id": "scene-03", "segment_id": "6b6e12d7-6ea8-44a7-98e6-27c746992003",
  "narration_start_seconds": 13.975, "narration_end_seconds": 24.425,
  "start_frame": 419, "end_frame": 740, "start_seconds": 13.967, "end_seconds": 24.667,
  "layout": "visual_top_text_bottom", "transition_in": "slide_up",
  "claim_ids": ["2a0f1f0f-08e0-42b1-8e53-866b6c2a948d"],
  "beats": [
    {"beat_id": "scene-03-beat-01", "start_frame": 419, "end_frame": 510,
     "narration_cue": "Those instructions can use", "component": "code_snippet",
     "animation": "typewriter", "on_screen_text": ["G-code"],
     "graphic_elements": [{"kind": "code_line", "label": "G1 X0 Y0", "color_role": "primary"}],
     "motion": "Lines type left to right; amber underline sweeps under G-code.",
     "is_illustrative_example": true},
    {"beat_id": "scene-03-beat-02", "start_frame": 510, "end_frame": 611,
     "narration_cue": "Think of it like a route", "component": "coordinate_grid",
     "animation": "draw_on", "on_screen_text": ["a route"], "is_illustrative_example": true},
    {"beat_id": "scene-03-beat-03", "start_frame": 611, "end_frame": 740,
     "narration_cue": "go to one corner", "component": "path_tracing",
     "animation": "trace_path", "on_screen_text": ["next corner"],
     "motion": "Nozzle eases between corners; path draws behind it.",
     "asset_requirements": [{"description": "Simple flat nozzle icon",
                             "kind": "original_vector", "origin": "create_original"}],
     "is_illustrative_example": true}
  ]
}
```

## Limitations

- Beat starts are word-proportional estimates. Real speech pacing varies, so a
  beat may land a few hundred milliseconds early or late. Forced alignment (or Kokoro
  token durations) could improve this later.
- One scene per segment is enforced. Scenes cannot span segments, but beats give
  variety within long segments.
- Review flags are lexical. They cannot judge whether a diagram's *shape* implies an
  unsupported claim. Human visual review remains required.
- A single invalid model response fails the whole request (no repair, no retry).
  The failure and its spending stay traceable.
- Storyboards are not reviewed or approved. All ten generic components now render
  through the Phase 5.2 adapters. Phase 5.3 adds
  [VisualCompositionAgent](VISUAL_COMPOSITION_AGENT.md), which consumes saved
  storyboard/context snapshots and preserves narration timing and identity. A
  renderable composition remains subject to human visual and factual review.
