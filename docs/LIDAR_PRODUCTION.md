# LogicFrame production 02 — LiDAR preparation (Phase 5.5A)

Status: real source input and editorial configuration prepared. No agent-generated
research, script, narration, storyboard or composition exists for this project yet.
No live call, script approval, model download or media generation was performed.
The project UUID below is reserved in this runbook; the normal live content command
will register it in the workspace. Dry-run does not create a database project.

| Setting | Prepared value |
| --- | --- |
| Project ID | `5055c238-e328-4107-9231-14505531563b` |
| Topic | How does LiDAR see the world? |
| Channel | LogicFrame |
| Category | `robotics` (supported vocabulary; technology is the broader subject) |
| Audience | Curious viewers without specialist knowledge |
| Platform | TikTok, 1080 × 1920, 9:16, 30 FPS |
| Target | 75 seconds; approximately 170–185 narration words |
| Scope | Pulsed time-of-flight LiDAR; no universal scanning-mechanism claim |
| Narration later | Kokoro `af_heart`, speed `1.0`; measure actual duration later |
| Design later | Existing Inter typography and default LogicFrame tokens |
| Source input | `inputs/sources/lidar.json`, real provenance, not a synthetic fixture |

## Source preparation

All four supplied original URLs were accessible and inspected on **2026-12-12**:

- [NOAA](https://oceanservice.noaa.gov/facts/lidar.html): pulsed laser ranging and
  three-dimensional spatial points; airborne-mapping context is qualified.
- [USGS](https://dmsdata.cr.usgs.gov/lidar-monitoring/what-is-lidar): reflection,
  return to the sensor and measurements combined into point clouds.
- [Analog Devices](https://www.analog.com/en/resources/glossary/time-of-flight.html):
  light speed, round-trip path and the distance equation.
- [Blickfeld](https://docs.blickfeld.com/qb2/en/manual-qbbasic/working_principles/operating_principle.html):
  pulsed ranging and one device-specific two-direction scanning example.

The input uses the existing SourceInput/Source contracts. `excerpts` contains only
brief verbatim fragments from the identified sections. `notes` labels paraphrases,
verification context and qualifications explicitly; notes are not extra evidence.
Publication dates remain null because original publication dates were not established.
NOAA's displayed last-update date is recorded separately in notes. Access/transcription
checks do not establish independent factual verification or approval of future narration.

The explanation should introduce an emitted pulse, reflection, return detection,
round-trip timing, the factor of two, directional measurements and a point cloud.
Use simplified colocated source/receiver geometry; label diagrams illustrative
and not to scale. Do not add unsupported performance numbers, range/precision,
eye-safety guarantees or claims about all sensors' mechanics. Do not depict every
pulse as guaranteed to yield a usable return. The agent should create original
narration; this preparation supplies no canned script.

## Exact content commands

Run this configuration block in zsh/bash from the repository root. The array only
reuses existing CLI arguments; it is not a new application configuration format.

```sh
LIDAR_ARGS=(
  --project-id 5055c238-e328-4107-9231-14505531563b
  --topic "How does LiDAR see the world?"
  --category robotics
  --audience "Curious viewers without specialist knowledge"
  --duration 75
  --sources inputs/sources/lidar.json
  --model gpt-6.1-terra
  --workspace data/workspace.sqlite3
  --ledger data/spending.sqlite3
  --editorial-angle "LogicFrame: explain pulsed time-of-flight LiDAR to a general audience. Open with a curiosity-driven question. Develop an intuitive progression from an emitted light pulse through reflection, return detection, round-trip timing, distance = speed of light × time / 2, measurements in different directions, and a 3D point cloud. Explain the factor of two as the outward and return journeys. State the pulsed time-of-flight scope explicitly; do not imply all LiDAR shares this ranging method or scanning mechanism. Treat Blickfeld's scanner as one device example, not a universal design. Aim for 170–185 narration words and narrate the equation naturally. Preserve qualifications and create original narration rather than following a predetermined script."
)

# Executed during preparation: no API call, key read, DB/project write or reservation.
.venv/bin/python -m scripts.run_content "${LIDAR_ARGS[@]}" --dry-run

# OWNER-ONLY LATER: billable, not executed during Phase 5.5A.
.venv/bin/python -m scripts.run_content "${LIDAR_ARGS[@]}" --provider openai --live --export
```

Content retains $5 monthly/$0.50 workflow/three-attempt limits and zero retries.
Exact downstream prompt sizes depend on earlier outputs. Inspect factual findings
and duration warnings before approving any script. Approval never authorizes publishing.
The live command will save/export beneath:
`data/exports/5055c238-e328-4107-9231-14505531563b/<workflow UUID>/`.

`prepare_request` adds printer guidance only when topic exactly equals the original
printer topic. The explicit LiDAR topic receives generic storytelling/pacing plus
these LiDAR preferences; no application code change is required. `robotics` is
valid; the compound string `robotics/technology` is not a category choice.

## Subsequent workflow — inspected, not executed

Use **this project's future returned IDs**, never the pilot's workflow/script,
revision, fingerprints or storyboard IDs. Templates below do not imply the required
artifacts already exist. Set `WORKFLOW`, `SCRIPT`, `REV`, `NARRATION_FP`, `STORYBOARD`
and `CAPTION_FP` from actual saved outputs; `OWNER` identifies the approving human.

| Step | Existing interface | Compatibility |
| --- | --- | --- |
| Research/script/review | `scripts.run_content` | Topic-aware; explicit parameters avoid printer defaults |
| Exact revision approval | `scripts.narration approve` | Project-independent; human must review the saved revision |
| Narration | `scripts.narration plan/generate --voice af_heart --speed 1.0` | Project-independent; offline after local model setup |
| Captions | `scripts.captions plan/generate` | Uses the new narration fingerprint; approved text preserved |
| Storyboard | `scripts.storyboard plan/generate` | One scene per actual script segment, not hardcoded to six |
| Visual composition | `scripts.visual_composition scene-plan/scene-generate` | New saved storyboard, bounded scene count and existing tokens/catalog |
| Generic rendering | Remotion `Visual-composition` with exported props | Visuals work; narration/captions are not integrated into this entry |
| Mastering | `scripts.master_video --input ... --output ... --render-manifest ...` | Paths configurable; requires video and audio, not a silent preview |

After factual/editorial review, the corresponding existing commands are:

```sh
.venv/bin/python -m scripts.narration plan --workflow-id "$WORKFLOW" --script-id "$SCRIPT" --revision "$REV" --voice af_heart --speed 1.0
# Owner-only approval and local narration; neither executed in 5.5A:
.venv/bin/python -m scripts.narration approve --workflow-id "$WORKFLOW" --script-id "$SCRIPT" --revision "$REV" --approved-by "$OWNER"
.venv/bin/python -m scripts.narration generate --workflow-id "$WORKFLOW" --script-id "$SCRIPT" --revision "$REV" --voice af_heart --speed 1.0
.venv/bin/python -m scripts.captions plan --workflow-id "$WORKFLOW" --script-id "$SCRIPT" --revision "$REV" --narration-fingerprint "$NARRATION_FP"
.venv/bin/python -m scripts.captions generate --workflow-id "$WORKFLOW" --script-id "$SCRIPT" --revision "$REV" --narration-fingerprint "$NARRATION_FP"
.venv/bin/python -m scripts.storyboard plan --workflow-id "$WORKFLOW" --script-id "$SCRIPT" --revision "$REV" --narration-fingerprint "$NARRATION_FP"
# Paid later, separately authorized:
.venv/bin/python -m scripts.storyboard generate --workflow-id "$WORKFLOW" --script-id "$SCRIPT" --revision "$REV" --narration-fingerprint "$NARRATION_FP" --provider openai --live
.venv/bin/python -m scripts.visual_composition scene-plan --storyboard-file "$STORYBOARD" --max-output-tokens 4096
.venv/bin/python -m scripts.visual_composition scene-generate --storyboard-file "$STORYBOARD" --max-output-tokens 4096 --provider openai --live
```

Content, storyboard and visual operations have separate bounded operation allowances
within the **same existing monthly ledger**. Narration and captions use local tools.
No download/generate command is needed merely to inspect compatibility.

## Actual downstream gaps and proposed minimal fixes

These are findings, **not implemented changes in Phase 5.5A**. Phase 5.5B resolved
gaps 1, 2 and 4 with the generic `Production` composition and isolated
`prepare_production` assets, following gap 3's guidance; see
[PRODUCTION_RENDERING.md](PRODUCTION_RENDERING.md). Gap 5 (finite catalog) still applies.

1. **Generic visuals omit narration and captions.**
   `renderer/src/composition/VisualCompositionView.tsx` contains neither Audio nor
   Captions. Proposed fix: an independent generic production wrapper composing this
   view with the existing Audio/Captions components and a validated render manifest;
   verify project/script/revision/narration/storyboard identities and duration. Keep
   the Pilot entry and its scene components untouched. Disable the development
   timeline readout for production, not provenance safeguards.

2. **Asset preparation uses a single destination and fixed audio URL.**
   `render/prepare.py` defaults to `renderer/public/prepared/current`, replaces that
   folder, and always emits `prepared/current/narration.wav`, even with another
   `--output`. `renderer/src/data/loadManifest.ts` also fixes the current manifest
   path. Merely changing output folders is insufficient and could use old audio.
   Proposed fix: validate a project/run-specific public prefix together with the
   output path, plus explicit manifest injection/path in the generic production
   wrapper. Preserve `prepared/current` and original defaults for the pilot.
   No preparation command was run.

3. **Pilot scene bindings are deliberately specific.**
   `Pilot.tsx` resolves `PILOT_COMPOSITIONS` by script ID and beat plan. Use the
   generic adapters and wrapper above; do not create LiDAR-specific React scenes.

4. **Mastering and npm render shortcuts default to pilot paths.**
   Existing `--input`, `--output` and `--render-manifest` can select new project/run
   files; no mastering logic change is needed. Do not use `render:pilot-preview`,
   default mastering paths or `--force` for this project. Integrate audio/captions
   first: mastering rejects silent inputs and verifies format, frames and duration.

5. **Existing visuals are finite educational diagrams.**
   Ten components and eleven operations support at most twelve elements per scene
   and twelve points per coordinate grid. There is no dedicated dense 3D point
   cloud, camera orbit, arbitrary equation layout or executable expression support.
   Use an explicitly illustrative sparse 2D projection, short plain-text equation
   labels, supported moving objects/paths and simple diagrams. A dense 3D requirement
   would be a later capability change, not an existing production feature.

6. **Some documentation is historical.**
   One older storyboard section describes components as planned, but current
   contracts mark all ten implemented. Renderer notes about needing bespoke scenes
   describe the Pilot path. Use the current catalog/generic entry for this project.

Default style is compatible: keep Inter and LogicFrame's background/cyan/purple/amber/
text roles unchanged. Word count is an editorial target; Kokoro `af_heart` at 1.0
determines actual pacing, pauses and final frame count when narration is generated.

## Verification scope

Preparation validates real SourceInput and WorkflowRequest and exercises the actual
content CLI dry-run. It checks topic/category/project, 75 seconds, 170–185-word
guidance, evidence, real provenance and absence of printer-specific instructions.
No application/renderer code or dependency changes are needed. No production
artifacts, approvals, credentials or spending history are modified.

Executed results: all four sources/11 evidence fragments validated; the exact
documented dry-run exited 0. Guarded invocation blocked SDK creation, key reads,
network/DNS and workspace/ledger access and still returned the same plan. No
printer-specific editorial text or research focus was inherited. All **27 existing
content-command tests** passed with warnings treated as errors. The private plan
copy is `data/preparation/lidar-5.5a-dry-run.json` (ignored). No new test framework,
application code, runtime dependencies or lockfile changes were necessary.
