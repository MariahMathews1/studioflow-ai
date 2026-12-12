# Local narration — Phase 3.1

Phase 3.1 turns one **owner-approved, saved script revision** into a single
narration file using the open-weight **Kokoro-82M** text-to-speech model running
locally. It covers no storyboards, video, captions, dashboards or publishing. No paid
API is involved. During implementation the full production narration was **not**
generated. The owner runs it with the commands below.

## Compatibility and license (checked 2026-12-12)

| Item | Finding |
| --- | --- |
| Package | `kokoro` 0.9.4 (PyPI), `requires-python >=3.10,<3.14` → Python 3.12 supported |
| Code license | Apache-2.0 ([hexgrad/kokoro](https://github.com/hexgrad/kokoro)) |
| Model license | Apache-2.0 ([hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M)). Card credits CC BY training data (Koniwa, SIWIS); no extra user restriction stated |
| Default voice | `af_heart`: American English, female, overall grade **A** (VOICES.md) |
| Output | 24 kHz mono audio. This project saves 16-bit PCM WAV |
| macOS ARM64 | Locked wheels exist for torch 2.15.0 (`cp312 macosx_14_0_arm64`), spaCy 3.8, and `espeakng-loader` (bundled espeak-ng dylib, so Homebrew espeak-ng is not required) |
| Verified locally | The locked extra installed into a throwaway venv imports cleanly (Python 3.12, arm64, macOS 26.5, MPS available). No weights were downloaded and no speech was synthesized |

Other American English voices include `af_bella` (A-), `af_nicole` (B-), and
`am_michael`/`am_fenrir`/`am_puck` (C+). Kokoro's README enables Apple GPU use with
`PYTORCH_ENABLE_MPS_FALLBACK=1`. By default, KPipeline uses CPU on a Mac, which is
adequate for an 82M model. Pass `--device mps` to opt in.

## Dependency isolation

Kokoro, PyTorch, transformers, spaCy and `en_core_web_sm` are in the optional
`narration` extra of pyproject.toml. A plain `uv sync --locked` installs none of them.
`studioflow_ai.narration` and `scripts.narration` import Kokoro/NumPy/Hugging Face only
inside `KokoroNarrationProvider`, so the tests and existing offline workflows never
load a speech model. `en_core_web_sm` is pinned as a locked wheel because misaki would
otherwise try to pip-install it at first use (uv virtual environments have no pip).

> A later plain `uv sync --locked` **removes** the extra. Keep using
> `uv sync --locked --extra narration` while you produce narration, or
> `uv sync --locked --extra narration --extra captions` once Phase 3.3 captions are
> installed ([CAPTIONS.md](CAPTIONS.md)).

## One-time setup (network)

```sh
export PATH="/opt/homebrew/opt/node@22/bin:/opt/homebrew/bin:$PATH"
source .venv/bin/activate
uv sync --locked --extra narration          # ≈1 GB of Python wheels (PyTorch etc.)
python -m scripts.narration download-model --voice af_heart
```

`download-model` is the **only** networked narration command. It caches
`config.json`, `kokoro-v1_0.pth` (≈327 MB) and `voices/af_heart.pt` in the Hugging
Face cache (`~/.cache/huggingface/hub/models--hexgrad--Kokoro-82M`). Run it again with
`--voice` for each additional voice.

## Offline inference

`sample` and `generate` set `HF_HUB_OFFLINE=1` and check that the model, config and
voice are already cached. If anything is missing they stop with
`NarrationModelMissingError` and never download silently.

## Workflow for the live pilot

Pilot IDs: project `a1000000-0000-4000-8000-000000000001`, workflow
`66639639-c0f3-47d9-b8dc-2c38de026d6d`, script `004ab1a8-1c9e-46ab-8d46-cc160d9e4d85`,
revision `1`.

```sh
# 1. Inspect (no model, no writes): segments, words, estimate, approval status
python -m scripts.narration plan \
  --workflow-id 66639639-c0f3-47d9-b8dc-2c38de026d6d \
  --script-id 004ab1a8-1c9e-46ab-8d46-cc160d9e4d85 --revision 1

# 2. Record owner approval after reading the script and the fact-check report
python -m scripts.narration approve \
  --workflow-id 66639639-c0f3-47d9-b8dc-2c38de026d6d \
  --script-id 004ab1a8-1c9e-46ab-8d46-cc160d9e4d85 --revision 1 \
  --approved-by "Mariah Mathews" \
  --notes "Script text approved for narration development only."

# 3. Short voice sample (fixed neutral text; no approval needed)
python -m scripts.narration sample --voice af_heart --speed 1.0

# 4. Complete narration
python -m scripts.narration generate \
  --workflow-id 66639639-c0f3-47d9-b8dc-2c38de026d6d \
  --script-id 004ab1a8-1c9e-46ab-8d46-cc160d9e4d85 --revision 1 \
  --voice af_heart --speed 1.0
```

Options: `--voice`, `--speed` (0.5–2.0), `--pause` (silence between segments,
default 0.25 s, 0–2 s), `--device cpu|mps`, `--force`, plus the global `--workspace`
and `--data-dir`. Approvals can be listed with
`python -m scripts.narration approvals --project-id <uuid>`.

## Script approval

- The approval uses the existing `ScriptApproval` contract, wrapped in an
  `ApprovalRecord` that also stores the workflow ID, the SHA-256 of the exact saved
  `VideoScript`, `scope: narration_development_only` and
  `publication_status: not_authorized`.
- Approval requires the saved workflow to contain that exact script ID and
  revision, and its status must be `awaiting_human_review` (factual review ready,
  no blocking findings). Revision-required and incomplete reviews are refused. The
  existing `VideoProject` aggregate validates the approval's revision reference.
- Records are append-only JSON files at
  `data/approvals/<project UUID>/<approval UUID>.json`, created exclusively and never
  rewritten. Approving the same snapshot again returns the existing record.
  The workspace database (schema v1), saved workflow snapshots, exports and the
  spending ledger are not modified. Saved snapshots still say `human_approval:
  not_approved`, because that field describes the workflow run, which grants no approval.
- Approval authorizes narration development only. It never authorizes publication.

## Generation and outputs

`generate` loads the saved script and requires an approval that matches the
workflow, script ID, revision and content hash. It synthesizes each segment's
`narration_text` verbatim, in `sequence_order`, writes each segment WAV, and joins
them with the configured pause into `narration.wav`. It measures every file with
**FFprobe** and records the results in `narration.json`.

```
data/narration/<project>/<script>/r<revision>/<fingerprint>/
├── narration.wav
├── narration.json
└── segments/01.wav … 06.wav
data/narration/samples/<voice>-<speed>x-<hash>.wav
```

For the pilot:
`data/narration/a1000000-0000-4000-8000-000000000001/004ab1a8-1c9e-46ab-8d46-cc160d9e4d85/r1/<fingerprint>/`.

`narration.json` records the project, workflow, script ID, revision and SHA-256;
the approval ID, approver and time; the voice, speed and pause; and model provenance
(provider, repo, license, package version, model file, Hugging Face snapshot
revision, model SHA-256, device, sample rate). For each segment it records the
text, word count, phonemes, estimate, file, SHA-256, measured duration and
start/end seconds. It also holds the narration SHA-256 and the measured timing
report. It always records `ai_generated: true`, `synthetic_voice: true`, a disclosure
notice, `disclosure_review: pending`, `human_audio_review: pending` and
`publication_status: not_authorized`, plus the upstream simulation/synthetic labels.

- **Reuse:** the fingerprint hashes the script hash, workflow, settings and model
  identity. If an intact identical output exists, it is reused with no synthesis.
  A modified or incomplete output is never silently reused. `--force` regenerates
  and renames the earlier directory to `<fingerprint>.superseded-<UTC time>`.
- **Failure:** work happens in a hidden temporary directory. A provider, FFprobe or
  write failure removes it and saves nothing. Errors use fixed messages, without
  narration text or library details.
- **Timing:** the measured total is compared with the 65–90 s target and reported as
  `within_target`, `too_short` or `too_long`. Narration is never truncated, sped up
  or rewritten to fit. The live script's segment estimates sum to 71.8 s; only the
  measured value counts.

## Limitations

- Pronunciation (e.g. "G-code", "FDM", "FFF") still needs human listening. Use the
  recorded phonemes and the sample command to check it. There is no lexicon override yet.
- Kokoro can produce slightly different audio across devices or library versions.
  The device is recorded, but it is excluded from the reuse fingerprint.
- There is no revocation command. A new script revision needs a new approval, and
  any text change produces a new hash, which invalidates the old approval for
  generation.
- The fake provider used by tests emits a tone and is labeled `is_fake: true`.
