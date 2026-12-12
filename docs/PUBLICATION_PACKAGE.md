# Generic production mastering and publication package (Phase 5.5D)

`python -m scripts.production_package` masters the review MP4 of any prepared
production, whether a scene assembly or a review revision. It then assembles a
publication package for the owner. It runs locally (FFmpeg, FFprobe and, for
the spot check, Remotion). It makes no provider calls, uploads nothing and
**never authorises publication**.

Three states are recorded separately, and none implies another:

| State | Recorded by | Where |
| --- | --- | --- |
| Visual approval | the owner, through `scripts.review_edit approve` | `review-revisions/<rev>/visual-approval.json` (scope `visual_only`) |
| Mastering verified | this tool, after every check passes | `mastering-report.json` (`approvals.mastering`) |
| Publication authorised | **only an explicit owner decision outside this tooling** | `production-package.json` `publication.status` stays `not_authorized` |

## Commands (from the repository root, Node 22 on `PATH` for the spot check)

```bash
.venv/bin/python -m scripts.production_package master \
  --review-video data/renderer/out/productions/<project>/<production>/review-preview.mp4 \
  --manifest renderer/public/prepared/productions/<project>/<production>/production-manifest.json \
  --visual-result <result.json the production was prepared from>

.venv/bin/python -m scripts.production_package package \
  --export-dir data/publication/<project>/<production> \
  --metadata data/publication-inputs/<name>.json
```

Exit code 1 on any refusal or failed check. Both commands refuse to overwrite.
The export root is `data/publication/` (ignored). It is kept separate from the
Phase 2.9 workflow exports in `data/exports/`.

## `master`: preflight, then Phase 4.4 mastering

1. **Visual binding.** The tool loads the visual result with full integrity
   checks: assembly currency, or a re-derived revision chain. It then checks
   that the result is the one the manifest was prepared from: result SHA-256,
   canonical composition and outline checksums, production id and kind.
2. **Visual approval.** For a review revision, the tool requires a live
   approval record that matches the revision's composition checksum. The
   prepared manifest's `human_visual_review` is a snapshot from preparation
   time and is not relied on.
3. **Review MP4.** The video gets every Phase 5.5B/5.5C `verify` check: probe,
   decoded frame count, duration, and the narration file hash. The audio
   content is checked against the narration: audible, level, content
   correlation, synchronisation, completeness, and captions over speech.
4. **Visual spot check.** A lossless Remotion still of the middle frame of each
   scene is rendered from the manifest and compared with the decoded MP4 frame.
   Every frame must reach PSNR ≥ 30 dB. A review MP4 rendered from a different
   composition fails: the LiDAR v1 review measured 20–24 dB against the
   revision manifest. `--skip-spot-check` exists for environments without
   Node 22.
5. **Mastering.** The unchanged Phase 4.4 `master_video` runs two-pass
   `loudnorm` with the H.264 stream copied (no re-encode) and AAC 192k at 48 kHz
   stereo. Targets are −16 LUFS, ≤ −2 dBTP (limiter at −2.5) and LRA ≤ 7 LU.
6. **Re-verification of the master.**
   - The Phase 4.4 checks: video stream MD5 identical, duration, loudness and
     true peak.
   - LRA within target.
   - An independent `ebur128` measurement: integrated, true peak and LRA.
   - Audio content against the narration (level excluded, since mastering
     changes it by design).
   - Decoded frames equal the manifest.
   - The review MP4's SHA-256 is unchanged.

Outputs: `final-master.mp4`, `final-master.json` (Phase 4.4 manifest) and
`mastering-report.json` (`studioflow.production-mastering.v1`).

## `package`: owner-facing publication package

The input is an authored `studioflow.publication-metadata.v1` JSON file
(`render/publication.py`):

- **Copy.** A title (5–100 characters), a description (20–2,200) and 3–8
  unique hashtags.
- **AI disclosure line.** It must appear verbatim in the description.
- **Copy claims.** Every factual sentence in the copy is mapped to approved
  research claim ids. The text must appear verbatim and the ids must exist.
- **Cover frame.** It must be inside the video and outside every caption
  interval.
- **Platform-policy review.** The sources read or found unavailable, plus any
  unresolved items.
- **Label and warning reviews.** Each has a verdict of `supported`,
  `needs_owner_review` or `not_supported`.
- **Fact-check file (optional).** The workflow's `fact_check.json`, bound to
  the project, script and revision, and cited as evidence only.

The package is refused if the master or manifest changed since mastering, or if
the metadata names another production.

| File | Contents |
| --- | --- |
| `final-master.mp4` | Mastered MP4 |
| `final-master.json`, `mastering-report.json` | Mastering manifest; preflight, binding, spot check, loudness and content checks |
| `production-manifest.json` | Byte copy of the prepared production manifest |
| `production-package.json` | `studioflow.publication-package.v1`: identity, production, verification, approvals, automated fact-check summary, readiness gates, SHA-256 of every file, `publication.status: not_authorized` |
| `tiktok-post.md` | Suggested title, description, hashtags and cover; each copy claim beside its research claim |
| `cover-frame-NNNN.png` | Cover frame decoded from the master |
| `source-references.md` | Research sources (publisher, URL, access date, excerpts) and claims |
| `ai-disclosure-checklist.md` | What AI produced, unticked checklist, platform-policy findings and unresolved items |
| `publication-readiness.md` | Every gate with evidence; the mastering summary; label and warning review |
| `publication-metadata.json`, `README.md` | Authored input copy; index |

### Readiness gates

The gates are:

- `visual_approval`
- `mastering`
- `narration_sync`
- `script_publication_approval` (blocking while the script approval scope is
  development-only)
- `factual_review` (blocking unless human factual approval exists, the research
  is no longer marked unverified and the visual fact-check is complete)
- `storyboard_review`
- `captions_review`
- `label_and_warning_review`
- `ai_disclosure`
- `platform_policy`
- `final_video_review`
- `publication_authorization`

The last three, `ai_disclosure`, `final_video_review` and
`publication_authorization`, are **always** blocking in generated output,
because only the owner can close them.

## Limitations

- The spot check samples one frame per scene. It catches a wrong composition or
  manifest, not every single-frame defect.
- The policy review is a dated snapshot. Platform rules change, so they must be
  re-confirmed at posting time.
- The tool prepares copy for the owner to edit. It does not post, schedule or
  apply platform labels.

See [LIDAR_REVIEW.md](LIDAR_REVIEW.md#phase-55d-mastering-and-publication-package)
for the first package, and [MASTERING.md](MASTERING.md) for the loudness
method.
