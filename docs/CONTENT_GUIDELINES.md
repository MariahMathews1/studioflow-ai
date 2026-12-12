# Content guidelines

These standards govern future content production. Phase 1 establishes the review
criteria; it does not create scripts, assets, narration, or video.

## Audience, structure, and originality

- Answer one focused technical question for a curious viewer without assuming
  engineering training. Define jargon when it first matters.
- Use an accurate hook, a clear mechanism, and a memorable takeaway. Do not
  promise more than the video explains.
- Create original scripts and explanatory scene designs. Research sources inform
  the explanation; do not copy their wording, animations, pacing, or clip sequence.
- Favor purposeful diagrams and motion that explain cause and effect. Do not
  assemble recycled clips or decorative stock footage as a substitute.
- Initial topics are technology, science, robotics, computing, and engineering.
  The first future pilot is “How does a 3D printer know where to move?”

The Phase 2.4 scriptwriting prompt encourages an accurate hook near the first
three seconds, approachable explanations, and a clear takeaway while allowing
different narrative structures. Prompt instructions cannot certify originality
or quality. Factual segments should cite supplied research claim IDs; creative
transitions can omit references. Human review must check semantic fidelity.

## Factual accuracy and sources

- Keep a claim-evidence record linking substantive factual statements to sources.
  Prefer primary documentation, original research, and authoritative technical
  references. Record titles, URLs, access dates, and useful sections or pages.
- Check surprising, disputed, or consequential claims against independent
  evidence where possible. Multiple pages repeating one origin are not
  independent confirmation.
- Track uncertainty and disagreement explicitly. Do not invent citations,
  quotations, measurements, demonstrations, or performance statistics.
- For the Phase 2.3 research worker, supply actual supporting material in source
  excerpts. Titles, URLs, and provenance notes alone are not evidence. Keep source
  records unchanged and retain simulation/synthetic labels with handoffs. Passing
  structural checks must never be presented as factual verification.
- Label analogies and simplifications. Explain their limits when omitting those
  limits would mislead. Avoid presenting one implementation as universal.
- A fact-checking agent can miss errors. Human review must resolve unsupported
  claims before narration or publication; unresolved claims block release.
- The Phase 2.5 worker reviews source support and actual narration separately,
  including uncited segments. Explicit coverage and a supported claim-report status
  do not prove that every assertion was found or correctly evaluated. Consult the
  combined result and keep human approval separate. Known uncertainty, unsupported
  assertions, or contradictions require revision even in a partial review.
- For the future printer pilot, distinguish the model, slicer, motion
  instructions, firmware, and physical movement during research. Verify how
  homing, positioning, calibration, and feedback differ across printer designs.
  Do not treat this planning outline as sourced factual content.

## Asset rights and provenance

- Prefer original assets and appropriately licensed open-source resources.
  “Available online” and “AI-generated” do not establish reuse rights.
- Keep an asset manifest with creator, source, license/version, permitted uses,
  required attribution, and any modification or distribution restrictions. Save
  the relevant license evidence locally with the project.
- Review fonts, music, sound effects, icons, code/templates, TTS models, and voice
  rights as well as images and video. Check commercial use terms before reuse in
  potentially monetized content.
- Do not use unlicensed clips, music, logos, or impersonated voices. Obtain
  appropriate permission before using an identifiable person's likeness or voice.
- Put generated and downloaded media under ignored `data/`; preserve its
  provenance outside Git. Recheck rights when the intended use changes.

## Narration and captions

- Use AI narration that is intelligible, natural enough for the explanation, and
  reviewed for technical pronunciation. Do not imply a real person spoke it.
- Draft for approximately 65–90 seconds, then measure the actual narration. Word
  count is only an estimate; do not speed speech to the point of poor comprehension.
- Scriptwriting reports a separate word-count estimate at configurable pacing
  (initial default 150 WPM). Large discrepancies flag an unfinished draft; no text
  is silently truncated. Provider segment estimates and future measured audio
  duration remain distinct. Retain upstream synthetic/simulation labels.
- Review numbers, units, acronyms, pauses, and emphasis against the approved script.
- Align captions to the final audio. Correct transcription errors and preserve
  technical meaning when splitting phrases. Regenerate timing after audio edits.
- Animate captions for readability: use strong contrast, readable type, stable
  placement, and enough time to read. Avoid covering the explanation.
- Inspect sound for clipping, abrupt cuts, uneven volume, and distracting effects.
  Set measurable audio targets when the production pipeline is implemented.

## Visual and technical quality

- Deliver vertical 9:16 at 1080 × 1920 and 30 FPS, approximately 65–90 seconds.
  Validate export properties with FFprobe when rendering exists.
- Make motion communicate a mechanism, relationship, or state change. Keep
  labels, scale, and direction consistent; clarify diagrams that are not to scale.
- Preview on a phone-sized display. Check caption placement, contrast, legibility,
  visual hierarchy, and accommodation of the current TikTok interface overlays.
  Verify current platform display constraints during release review.
- Check the entire final video for broken assets, black frames, jumps, audio
  drift, caption errors, and mismatches between narration and animation.
- Avoid unnecessary flashing, excessive motion, or relying on color alone to
  convey essential information. Review clarity with audio off as well as on.

## AI disclosure and release review

- Maintain an internal record of AI assistance, tools/models, and generated
  narration or assets for each video.
- Before publication, check current TikTok rules and applicable disclosure
  requirements using official sources. Record the review date and decision;
  do not assume today's policy will apply to later releases.
- Review whether synthetic narration, imagery, or simulations need a label or
  explanatory context. Disclosures must be accurate and must not suggest that
  generated footage is a real recording of an event or experiment.
- Do not present automated fact checking as certification. Keep source and rights
  records available to the human reviewer.
- A human reviews factual support, originality, rights, narration, captions,
  technical quality, disclosures, and the final export. Record approval against
  the exact final artifact when approval persistence is implemented.
- Revisions after approval require renewed review. No automated agent may approve
  publication on the human's behalf.

The future release checklist is complete only when every applicable item is
reviewed, remaining uncertainty is resolved, and the human approves publication.

Phase 2.6 workflow terminal statuses are execution/editorial signals only.
awaiting_human_review does not clear duration discrepancies, rights, visual/audio
quality, disclosures, or final-video review. Workflow completion never marks
human approval or publishing authorization; preserve all synthetic/simulation labels.
