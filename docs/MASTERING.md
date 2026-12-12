# Final mastering and export (Phase 4.4)

`python -m scripts.master_video` turns the rendered review MP4 into a mastered MP4
using local FFmpeg and FFprobe. It also writes a small production manifest. The
mastered video stays **pending final owner review and publication approval**.
Nothing is published.

## Command (from the repository root)

```bash
npm --prefix renderer run render:pilot-preview   # if the review MP4 does not exist yet (Node 22 on PATH)
.venv/bin/python -m scripts.master_video          # add --force to replace an existing master
```

Defaults: `--input data/renderer/out/pilot-full-preview.mp4`,
`--output data/renderer/out/pilot-mastered.mp4`, and
`--render-manifest renderer/public/prepared/current/render-manifest.json`. The
manifest is written next to the output as `pilot-mastered.json`. Both files are
Git-ignored under `data/`. The command prints a summary and exits with code 1 if any
verification check fails. The output is still written in that case, and its manifest
records `"status": "verification_failed"`.

## What it does

1. **Measure:** FFmpeg `loudnorm` (EBU R128) analyses the review audio for
   integrated loudness, true peak, loudness range and threshold.
2. **Normalize (second pass):** `loudnorm` runs again with those measured values,
   then `aresample=48000`, and is encoded as AAC-LC stereo, 48 kHz, 192 kb/s. The
   video is stream-copied (`-c:v copy`), so it is never re-encoded. No filter changes
   tempo, trims or pads, so the speech speed and the complete narration are
   preserved.
3. **Verify the encoded result:** it measures loudness and true peak again after AAC
   encoding, then checks the following:
   - The copied video bitstream's MD5 equals the input's.
   - The video is H.264, 1080 × 1920 at 30 fps, with the frame count and duration
     unchanged. The frame count also equals the render manifest's.
   - The audio is AAC, 48 kHz stereo. Both streams start together, the audio covers
     the full narration, and it ends within 0.1 s of the video.
   - Integrated loudness is within ±0.5 LU of the target, and true peak is at or
     below the target.
   - The input's SHA-256 is unchanged.
4. **Manifest (`studioflow.master-manifest.v1`):**
   - input, output and render-manifest SHA-256 hashes;
   - the project, workflow, script, narration, storyboard and caption identity,
     copied from the render manifest the preview was rendered from;
   - the settings and the normalization type;
   - loudness and probe data before and after, and every check result;
   - AI narration disclosure metadata (synthetic voice, model, notice; platform AI
     label review required);
   - review statuses;
   - `publication.status: "not_authorized"`.

## Settings (channel house targets, not platform requirements)

| Setting | Default | Flag |
| --- | --- | --- |
| Integrated loudness | −16 LUFS | `--integrated` |
| True peak | −2 dBTP | `--true-peak` |
| Loudness range target | 7 LU | `--lra` |
| True-peak margin | 0.5 dB | `--true-peak-margin` |
| AAC bitrate | 192k | `--audio-bitrate` |

The limiter aims at *target − margin* (−2.5 dBTP), because AAC encoding can
overshoot. Without the margin, a trial measured −1.86 dBTP after encoding.

When the gain needed to reach the target would push peaks past the limit, `loudnorm`
cannot use pure linear gain. It reports `normalization_type: dynamic` and applies a
smooth gain with true-peak limiting. This is the case for the pilot: it needs about
+6.4 dB, and its peaks were already at −2.6 dBTP. The manifest records the mode.

## Pilot result (2026-12-12)

| | Integrated | True peak | LRA |
| --- | --- | --- | --- |
| Review MP4 (before) | −22.36 LUFS | −2.59 dBTP | 2.9 LU |
| Mastered MP4 (after AAC) | −16.02 LUFS | −2.46 dBTP | 2.7 LU |

An independent check with `ebur128` gave −16.0 LUFS and −2.5 dBTP. All 15
verification checks passed, and the review MP4's SHA-256 was unchanged.

## Generic productions (Phase 5.5D)

`scripts.production_package master` reuses `master_video` unchanged for any
prepared production. It adds a binding and visual-approval preflight, a
rendered-still spot check and independent `ebur128` and content re-verification;
see [PUBLICATION_PACKAGE.md](PUBLICATION_PACKAGE.md).

LiDAR review revision `4dcb0c42-…` (2026-12-12):

| | Integrated | True peak | LRA |
| --- | --- | --- | --- |
| Review MP4 (before) | −22.47 LUFS | −3.94 dBTP | 2.9 LU |
| Mastered MP4 (`loudnorm` after AAC) | −16.05 LUFS | −2.47 dBTP | 2.6 LU |
| Mastered MP4 (`ebur128`) | −16.0 LUFS | −2.5 dBTP | 2.8 LU |

- **Normalization.** Dynamic.
- **Checks.** All 26 checks passed.
- **Streams.** The H.264 stream is bit-identical (2,078 decoded frames,
  69.267 s).
- **Narration in the master.** Envelope correlation 0.996, 0 ms offset, 100 %
  coverage.

## Background music

Music is disabled (`background_music.enabled: false`). `MasteringSettings.soundtrack`
takes a `SoundtrackSpec` (file, license reference, gain), but any value is currently
rejected. Adding music later means mixing a licensed track under the narration
before the loudness passes, with ducking and the license recorded in the manifest. It
needs its own review.

## Limitations

- The identity block describes the render manifest the preview was rendered from.
  The MP4 itself carries no embedded identity, so render and master from the same
  preparation.
- The pilot uses dynamic normalization (limiting) rather than pure gain, and LRA stays
  about 2.7 LU: the target is a ceiling, and loudness range is never expanded.
- AAC adds about 48 ms of end padding (73.200 s audio vs 73.133 s video, within the
  0.1 s check). Speech onsets were confirmed aligned with the review audio.
- No music, sound design or per-platform variants. Mastering does not approve or
  publish anything.
