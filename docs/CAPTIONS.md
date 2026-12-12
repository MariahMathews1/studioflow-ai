# Synchronized captions — Phase 3.3

Phase 3.3 produces word-timed captions for an approved, intact narration. It uses
local OpenAI Whisper `base.en` speech recognition and keeps the **approved script as
the authoritative caption text**. Recognition provides timing only. No paid API is
involved. Nothing was downloaded or transcribed during implementation; the owner
runs the commands below.

## Compatibility (checked 2026-12-12)

| Item | Finding |
| --- | --- |
| Package | `openai-whisper` 20250625; `requires-python >=3.8`, classifiers through 3.13 |
| License | MIT for code **and** model weights (README, LICENSE) |
| Model | `base.en`: 74M parameters, ~1 GB VRAM. English-only `.en` models "tend to perform better" for tiny/base |
| Dependencies | numba 0.68.1, llvmlite 0.50.0, tiktoken 0.14.0 (cp312 macOS arm64 wheels), more-itertools; torch and numpy shared with Kokoro; triton only on Linux x86_64 |
| Lock impact | Purely additive: five new packages, no existing version changed (numpy 2.5.5, torch 2.15.0, kokoro 0.9.4) |
| Verified locally | Both extras together installed into a throwaway Python 3.12 arm64 venv. `whisper`, `whisper.timing` and numba import cleanly. No model was downloaded and no audio was transcribed |
| Runtime | Whisper decodes audio with the `ffmpeg` command-line tool, which the environment check already requires |

The README doesn't document word timestamps or the cache path. They were confirmed
from the installed source: `transcribe(..., word_timestamps=True, initial_prompt=...)`,
and `load_model(name, download_root=...)` defaults to `$XDG_CACHE_HOME/whisper` or
`~/.cache/whisper`.

## Installation

```sh
export PATH="/opt/homebrew/opt/node@22/bin:/opt/homebrew/bin:$PATH"
source .venv/bin/activate
uv sync --locked --extra narration --extra captions
```

Always name **both** extras. A uv sync removes packages from any extra it is not asked for.

## Model download (network, once) vs offline inference

```sh
python -m scripts.captions download-model
```

This fetches the official `base.en.pt` checkpoint (~140 MB) into `~/.cache/whisper`.
Whisper verifies the SHA-256 embedded in the official URL
(`25a8566e…0ead`), and StudioFlow checks it again. `generate` hashes the cached file
**before** calling Whisper and refuses to run if the file is missing or different
(`RecognizerModelMissingError`). Whisper itself would otherwise download a missing
model, so `generate` can never trigger a network download. Use `--model-dir` for a
different cache folder.

## Pilot commands

```sh
# Plan: verifies identity and hashes; no model load, recognition, or writes
python -m scripts.captions plan \
  --workflow-id 66639639-c0f3-47d9-b8dc-2c38de026d6d \
  --script-id 004ab1a8-1c9e-46ab-8d46-cc160d9e4d85 --revision 1 \
  --narration-fingerprint 4df8bcbfc3bd1e77

# Generate (offline)
python -m scripts.captions generate \
  --workflow-id 66639639-c0f3-47d9-b8dc-2c38de026d6d \
  --script-id 004ab1a8-1c9e-46ab-8d46-cc160d9e4d85 --revision 1 \
  --narration-fingerprint 4df8bcbfc3bd1e77

# Inspect (add --full for the complete captions.json)
python -m scripts.captions show \
  --workflow-id 66639639-c0f3-47d9-b8dc-2c38de026d6d \
  --script-id 004ab1a8-1c9e-46ab-8d46-cc160d9e4d85 --revision 1 \
  --narration-fingerprint 4df8bcbfc3bd1e77
```

Options: `--min-words` (default 3), `--max-words` (6), `--max-line-chars` (24),
`--force` (regenerate; the earlier output is renamed `*.superseded-<UTC>` and kept).

## Approach

1. **Inputs.** The Phase 3.2 `load_inputs` check runs first. It requires the exact
   saved script revision, a matching owner approval, the script SHA-256, the narration
   fingerprint, and intact `narration.wav` and segment hashes. Each segment file is
   hashed again immediately before recognition.
2. **Per-segment recognition.** Each `segments/NN.wav` is transcribed separately on
   CPU with `temperature 0`, `word_timestamps`, `condition_on_previous_text False`
   and `fp16 False`. A short glossary prompt helps spelling only ("G-code, G1,
   Klipper, Marlin, XYZ, …"). Local word times are offset by the segment's
   **measured** start to build the global timeline.
3. **Alignment.** Script tokens are the whitespace words of the approved text,
   with punctuation kept. Script and recognized words are normalized: lowercase,
   alphanumeric only, digits spelled out. They are then aligned character by
   character, so `G-code`↔`G code`, `G-one`↔`G1`, `XYZ`↔`X Y Z` and `aren't`
   align cleanly. Each script word is labeled:
   - `recognized`: all of its characters matched; uses the recognizer's word times
   - `partial_match`: at least 50% matched (e.g. `Klipper's` heard as `Clipper's`); times kept, mismatch reported
   - `interpolated`: unmatched; spread across the gap between neighbouring anchors, weighted by length
   Times are then clamped to be ordered and within the segment.
4. **Warnings** are reported, never hidden:
   - `recognition_mismatch`: differences other than identical-letter splits or merges
   - `extra_recognized_words`: recognized but not in the script, so not captioned
   - `low_confidence`: probability below 0.5
   - `interpolated_timing`
   - `segment_not_recognized`
   - `timing_adjusted`
   Each segment is rated `aligned`, `partially_estimated` or `estimated`. The track's
   `sync_status` is `word_level_recognized` only when every word was fully recognized.
5. **Grouping.** Captions never cross segment boundaries. Each holds 3–6 words in at
   most two balanced lines of 24 characters or fewer. Captions break at sentence ends
   and, once long enough, at clause punctuation. Short orphans are merged into, or
   take words from, the previous group.
6. **Caption timing.** A caption starts at its first word and ends after its last
   word plus a 0.25 s hold, with at least 0.6 s on screen. It is capped at the next
   caption's start and at the measured duration, and gets 30 FPS frames. Captions
   cannot overlap or exceed 73.125 s / frame 2194 (enforced by the contract).

## Outputs

```
data/captions/<project>/<script>/r<revision>/<narration fingerprint>/<caption fingerprint>/
├── captions.json   # CaptionTrack
└── captions.srt
```

For the pilot:
`data/captions/a1000000-0000-4000-8000-000000000001/004ab1a8-1c9e-46ab-8d46-cc160d9e4d85/r1/4df8bcbfc3bd1e77/<caption fingerprint>/`.

`captions.json` records:
- **Identity:** project, workflow, script ID, revision and SHA-256; narration fingerprint, SHA-256 and duration; `total_frames`.
- **Recognizer provenance:** provider, model, license, package version, model file, model SHA-256, device, decoding parameters.
- **Settings:** grouping and style.
- **Per segment:** offset, duration, audio file and SHA-256, word counts by timing source, mean confidence, status.
- **Captions:** ID, segment ID and order, verbatim text, lines, seconds, frames, timing source, and per-word timings with source, confidence and recognized text.
- **Review:** warnings, `sync_status`, `sync_note`, `srt_sha256`, `review_status: unreviewed`, `publication_status: not_authorized`.

The caption fingerprint hashes the narration and script hashes, recognizer
provenance, grouping and style. An identical intact output is reused without
recognition. A modified output (bad SRT hash or invalid JSON) is refused, never
silently reused.

## Caption style (planned for Remotion)

Inter, weight 700 (600 allowed), 64 px. Off-white `#F8FAFC` text, with the active
word highlighted cyan `#22D3EE`. At most two lines, inside the storyboard caption
safe area **x=72, y=1320, width=936, height=260**. The validator ties the area to
`ChannelStyle.caption_reserved_area`. Phase 4.1 renders this style in Remotion (see [RENDERER.md](RENDERER.md)).

## Limitations

- Whisper word timestamps come from cross-attention alignment. They are typically
  within about 0.1–0.3 s, not phoneme-exact. Interpolated words are estimates and labeled.
- The glossary prompt slightly biases spelling toward the technical terms. Mismatch
  reports therefore show differences in what was recognized, not proof of mispronunciation.
- `base.en` on CPU is chosen for simplicity and size. Recognition of synthetic
  (Kokoro) speech has not been measured yet; review the warnings after the first run.
- Captions show script punctuation verbatim (e.g. trailing commas); styling choices
  belong to the future renderer.
