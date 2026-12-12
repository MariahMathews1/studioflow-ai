"""Generic publication package (Phase 5.5D): assembles, never publishes.

Builds, inside a mastered production's export folder:

- the suggested post copy (title, description, hashtags), validated against the
  research claims it cites;
- a cover frame taken from the verified master;
- source references, an AI-disclosure checklist and a readiness report;
- `production-package.json`, which records the provenance, verification results
  and checksums of every file.

Publication authorisation is never set here. Visual approval, mastering
verification and publication are separate, explicitly recorded states. The
readiness report lists every unresolved gate as a blocker.
"""

from datetime import date, datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
from typing import Literal, Self
from uuid import UUID

from pydantic import Field, ValidationError, field_validator, model_validator

from studioflow_ai.models import ContractModel
from studioflow_ai.visual.agent import VisualCompositionRequest
from .master import MasteringError, file_sha256
from .production_master import MASTER_NAME

PACKAGE_SCHEMA = "studioflow.publication-package.v1"


class CopyClaim(ContractModel):
    text: str = Field(min_length=3, max_length=300)
    claim_ids: tuple[UUID, ...] = Field(min_length=1)


class PolicySource(ContractModel):
    title: str
    url: str = Field(pattern=r"^https://")
    status: Literal["read", "unavailable"]
    finding: str = Field(min_length=3, max_length=1500)


class PolicyReview(ContractModel):
    reviewed_on: date
    reviewer: str
    sources: tuple[PolicySource, ...] = Field(min_length=1)
    unresolved: tuple[str, ...] = ()


class LabelReview(ContractModel):
    subject: str
    verdict: Literal["supported", "needs_owner_review", "not_supported"]
    finding: str = Field(min_length=10, max_length=2000)
    evidence: tuple[str, ...] = Field(min_length=1)


class Cover(ContractModel):
    frame: int = Field(ge=0)
    reason: str = Field(min_length=10, max_length=500)


class PublicationMetadata(ContractModel):
    metadata_schema: Literal["studioflow.publication-metadata.v1"]
    project_id: UUID
    production_id: UUID
    title: str = Field(min_length=5, max_length=100)
    description: str = Field(min_length=20, max_length=2200)
    hashtags: tuple[str, ...] = Field(min_length=3, max_length=8)
    ai_disclosure_line: str = Field(min_length=10, max_length=200)
    copy_claims: tuple[CopyClaim, ...] = Field(min_length=1)
    cover: Cover
    policy_review: PolicyReview
    label_reviews: tuple[LabelReview, ...] = ()
    fact_check_file: str | None = None  # Phase 2.x workflow export fact_check.json, cited as evidence only
    prepared_by: str = Field(min_length=1, max_length=120)

    @field_validator("hashtags")
    @classmethod
    def check_tags(cls, tags):
        import re
        if any(re.fullmatch(r"#[A-Za-z][A-Za-z0-9_]{1,40}", t) is None for t in tags) or len({t.lower() for t in tags}) != len(tags):
            raise ValueError("hashtags must be unique #Words")
        return tags

    @model_validator(mode="after")
    def check_copy(self) -> Self:
        if self.ai_disclosure_line not in self.description:
            raise ValueError("the description must contain the AI disclosure line verbatim")
        if any(c.text not in self.description and c.text not in self.title for c in self.copy_claims):
            raise ValueError("every cited copy claim must appear verbatim in the title or description")
        return self


class PackageError(ValueError):
    """The package cannot be built; nothing further was written."""


def _md_table(rows: list[tuple[str, ...]], header: tuple[str, ...]) -> str:
    esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")  # noqa: E731
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    return "\n".join(lines + ["| " + " | ".join(esc(c) for c in row) + " |" for row in rows]) + "\n"


def load_fact_check(path: str | None, manifest: dict) -> dict | None:
    """Summary of the workflow's automated fact check, bound to this script revision."""
    if path is None:
        return None
    try:
        data = json.loads(Path(path).read_text("utf-8"))
        report = data["report"]["research_report"]
        segments = data["report"]["segment_reviews"]
    except (OSError, ValueError, KeyError, TypeError):
        raise PackageError("The fact-check file is missing or invalid.") from None
    identity = manifest["identity"]
    if (report["project_id"], report["script_id"], report["script_revision"]) != (
            identity["project_id"], identity["script_id"], identity["script_revision"]):
        raise PackageError("The fact-check report belongs to a different script revision.")
    findings = [f for s in segments for f in s["findings"]]
    return {"file": str(Path(path).resolve()), "sha256": file_sha256(Path(path)), "scope": data["report"]["scope"],
            "outcome": data["outcome"], "has_blocking_findings": data["has_blocking_findings"],
            "claims_supported": sum(f["status"] == "supported" for f in report["findings"]), "claims": len(report["findings"]),
            "assertions_supported": sum(f["status"] == "supported" for f in findings), "assertions": len(findings),
            "human_approval": data["human_approval"], "model": data.get("model")}


def readiness(report: dict, manifest: dict, request: VisualCompositionRequest, metadata: PublicationMetadata,
              result_status: dict, fact_check: dict | None = None) -> list[dict]:
    """Every gate between this artifact and publication, with its evidence. Never marks publication."""
    approval = report["visual"]["visual_approval"]
    research_unverified = "UNVERIFIED" in request.context.research.summary.upper() or "NOT FACT-CHECKED" in request.context.research.summary.upper()
    provenance = manifest["provenance"]
    labels = [r for r in metadata.label_reviews if r.verdict != "supported"]
    rows = [
        ("visual_approval", "Owner visual approval of the exact composition",
         "complete" if approval else "blocking",
         f"Approved by {approval['approved_by']} at {approval['approved_at']} (scope {approval['scope']})" if approval else "Not recorded"),
        ("mastering", "Mastered audio and video verified", "complete" if report["verification"]["passed"] else "blocking",
         f"{sum(report['verification']['checks'].values())}/{len(report['verification']['checks'])} checks passed"),
        ("narration_sync", "Narration complete and synchronised with captions in the master",
         "complete" if all(v for k, v in report["verification"]["checks"].items() if k.startswith("audio_content:")) else "blocking",
         f"offset {report['master_audio_content']['offset_ms']} ms, coverage {report['master_audio_content']['speech_coverage']}"),
        ("script_publication_approval", "Script approved for publication (not only for development)",
         "complete" if request.approval.scope not in {"narration_development_only"} else "blocking",
         f"Recorded approval scope: {request.approval.scope}"),
        ("factual_review", "Human factual review of research claims and on-screen text",
         "blocking" if research_unverified or result_status["visual_fact_check_status"] != "fact_checked"
         or fact_check is None or fact_check["human_approval"] != "approved" else "complete",
         (f"Automated fact check ({fact_check['scope']}, {fact_check['model']}): {fact_check['claims_supported']}/{fact_check['claims']} claims "
          f"and {fact_check['assertions_supported']}/{fact_check['assertions']} script assertions supported, blocking findings: "
          f"{fact_check['has_blocking_findings']}; human approval: {fact_check['human_approval']}. " if fact_check else "No fact-check report supplied. ")
         + f"Research marked unverified: {research_unverified}; visual fact-check status: {result_status['visual_fact_check_status']}"),
        ("storyboard_review", "Storyboard reviewed", "complete" if provenance.get("storyboard_review_status") == "approved" else "blocking",
         f"Status: {provenance.get('storyboard_review_status')}"),
        ("captions_review", "Captions reviewed (text and timing)", "complete" if provenance.get("captions_review_status") == "approved" else "blocking",
         f"Status: {provenance.get('captions_review_status')}; sync {manifest['captions'].get('sync_status')}, "
         f"{manifest['captions'].get('estimated_word_count')} estimated words, {manifest['captions'].get('warning_count')} warnings"),
        ("label_and_warning_review", "New on-screen labels and advisory warnings reviewed",
         "complete" if not labels else "blocking",
         f"{len(metadata.label_reviews)} reviewed; {len(labels)} need owner decision"),
        ("ai_disclosure", "AI disclosure checklist completed by the owner", "blocking", "See ai-disclosure-checklist.md"),
        ("platform_policy", "Current platform AI-content rules confirmed",
         "blocking" if metadata.policy_review.unresolved else "complete",
         f"Reviewed {metadata.policy_review.reviewed_on}; unresolved: {len(metadata.policy_review.unresolved)}"),
        ("final_video_review", "Owner watched the final mastered MP4", "blocking", "Pending"),
        ("publication_authorization", "Owner explicitly authorises publication", "blocking",
         "Not authorised. Tooling never sets this."),
    ]
    return [{"gate": g, "description": d, "status": s, "evidence": e} for g, d, s, e in rows]


def build_publication_package(export_dir: Path, metadata_file: Path) -> dict:
    export_dir = Path(export_dir)
    report_file = export_dir / "mastering-report.json"
    try:
        report = json.loads(report_file.read_text("utf-8"))
        metadata = PublicationMetadata.model_validate_json(Path(metadata_file).read_text("utf-8"))
    except (OSError, ValueError, ValidationError) as exc:
        raise PackageError(f"Mastering report or metadata is missing or invalid ({type(exc).__name__}).") from None
    master = export_dir / MASTER_NAME
    manifest_file = Path(report["production_manifest"]["path"])
    if (report.get("status") != "mastered_verified" or not report["verification"]["passed"]
            or file_sha256(master) != report["master"]["sha256"]
            or file_sha256(manifest_file) != report["production_manifest"]["sha256"]):
        raise PackageError("The master or its production manifest is unverified or changed since mastering.")
    manifest = json.loads(manifest_file.read_text("utf-8"))
    if (str(metadata.project_id), str(metadata.production_id)) != (manifest["identity"]["project_id"], manifest["production"]["production_id"]):
        raise PackageError("The metadata names a different project or production.")
    result_file = Path(report["visual"]["result"])
    request = VisualCompositionRequest.model_validate_json((result_file.parent / "request.json").read_text("utf-8"))
    result_status = json.loads(result_file.read_text("utf-8"))
    research = request.context.research
    claims = {c.id: c for c in research.claims}
    unknown = {str(i) for c in metadata.copy_claims for i in c.claim_ids} - {str(i) for i in claims}
    if unknown:
        raise PackageError(f"Copy cites claims that are not in the approved research: {sorted(unknown)}")
    total = manifest["video"]["duration_in_frames"]
    captioned = [(c["start_frame"], c["end_frame"]) for c in manifest["captions"]["items"]]
    fact_check = load_fact_check(metadata.fact_check_file, manifest)
    if metadata.cover.frame >= total or any(a <= metadata.cover.frame < b for a, b in captioned):
        raise PackageError("The cover frame must be inside the video and free of captions.")
    names = {"cover": f"cover-frame-{metadata.cover.frame:04d}.png", "post": "tiktok-post.md", "sources": "source-references.md",
             "disclosure": "ai-disclosure-checklist.md", "readiness": "publication-readiness.md",
             "manifest": "production-manifest.json", "metadata": "publication-metadata.json", "package": "production-package.json",
             "index": "README.md"}
    if any((export_dir / n).exists() for n in names.values()):
        raise PackageError("Package files already exist; nothing was overwritten.")

    # Cover frame from the verified master (decoded frame N).
    cover = export_dir / names["cover"]
    extracted = subprocess.run(["ffmpeg", "-v", "error", "-n", "-i", str(master), "-vf", f"select=eq(n\\,{metadata.cover.frame})",
                                "-frames:v", "1", "-fps_mode", "passthrough", str(cover)], capture_output=True, text=True)
    if extracted.returncode != 0 or not cover.exists():
        raise MasteringError("The cover frame could not be extracted.")
    shutil.copyfile(manifest_file, export_dir / names["manifest"])
    shutil.copyfile(metadata_file, export_dir / names["metadata"])

    sources = {s.id: s for s in research.sources}
    tags = " ".join(metadata.hashtags)
    (export_dir / names["post"]).write_text(
        f"# Suggested TikTok post (draft; not authorised for publication)\n\n"
        f"**Title:** {metadata.title}\n\n**Description:**\n\n{metadata.description}\n\n**Hashtags:** {tags}\n\n"
        f"**Cover:** `{names['cover']}` (frame {metadata.cover.frame}, {metadata.cover.frame / 30:.2f} s). {metadata.cover.reason}\n\n"
        f"## Copy claim check\n\n" + _md_table([(c.text, "; ".join(claims[i].statement for i in c.claim_ids))
                                                 for c in metadata.copy_claims], ("Copy", "Approved research claim")),
        encoding="utf-8")
    (export_dir / names["sources"]).write_text(
        "# Source references\n\nFrom the approved research brief used for the script, storyboard and visuals. "
        f"Research status: {research.summary.split('.')[0]}.\n\n"
        + _md_table([(s.publisher, s.title, s.url, str(s.retrieval_date), "; ".join(f"“{x}”" for x in s.excerpts))
                     for s in research.sources], ("Publisher", "Title", "URL", "Accessed", "Excerpts"))
        + "\n## Claims\n\n" + _md_table([(c.statement, ", ".join(sources[s].publisher for s in c.source_ids)) for c in research.claims],
                                       ("Claim", "Sources")),
        encoding="utf-8")
    audio = manifest["audio"]
    policy_rows = [(s.title, s.url, s.status, s.finding) for s in metadata.policy_review.sources]
    (export_dir / names["disclosure"]).write_text(
        "# AI disclosure checklist (owner to complete)\n\n"
        "Nothing here has been ticked by tooling. Record the reviewer and date beside each item.\n\n"
        "## What AI produced\n\n"
        f"- **Narration:** synthetic voice, local text-to-speech: model `{audio.get('model')}`, voice `{audio.get('voice')}`. "
        f"Recorded notice: “{manifest['provenance'].get('narration_notice')}”\n"
        f"- **Visuals:** animated diagram compositions drafted by an AI agent (`{result_status.get('model')}`), "
        f"then validated and human-edited (review revision chain: {', '.join((report['visual']['revision'] or {}).get('revision_chain', [])) or 'none'}). "
        "They are original diagrams, not recordings, and they show no realistic people or scenes.\n"
        "- **Script and research:** drafted with AI assistance from the cited sources, then human-approved for "
        f"{request.approval.scope.replace('_', ' ')}.\n"
        "- **Captions:** the approved script text, word-timed by local speech recognition "
        f"(sync {manifest['captions'].get('sync_status')}).\n\n"
        "## Checklist\n\n"
        f"- [ ] The description contains the disclosure line: “{metadata.ai_disclosure_line}”\n"
        "- [ ] Apply TikTok's AI-generated content label in the post settings, or record why it is not applied. "
        "Confirm the current label mechanics in the app (see the unresolved items below).\n"
        "- [ ] Confirm that the on-screen “Illustrative” and “Conceptual schematic” tags and the device-specific qualification are still visible.\n"
        "- [ ] Confirm that nothing implies the diagrams are real recordings, measurements or a specific product demonstration beyond the cited Blickfeld example.\n"
        "- [ ] Confirm that the synthetic voice does not imitate a real person.\n"
        "- [ ] Re-review if anything changes after approval: video, audio, captions or copy.\n"
        "- [ ] Record the reviewer, date and decision.\n\n"
        f"## Platform policy check ({metadata.policy_review.reviewed_on}, {metadata.policy_review.reviewer})\n\n"
        + _md_table(policy_rows, ("Source", "URL", "Status", "Finding"))
        + ("\n**Unresolved (owner):**\n\n" + "\n".join(f"- {u}" for u in metadata.policy_review.unresolved) + "\n"
           if metadata.policy_review.unresolved else ""),
        encoding="utf-8")
    gates = readiness(report, manifest, request, metadata, result_status, fact_check)
    blockers = [g for g in gates if g["status"] == "blocking"]
    loud = report["loudness"]
    (export_dir / names["readiness"]).write_text(
        "# Publication readiness\n\n"
        f"**Status: NOT AUTHORISED FOR PUBLICATION.** {len(blockers)} of {len(gates)} gates are open. "
        "Visual approval and mastering verification do not authorise publication.\n\n"
        + _md_table([(g["gate"], g["description"], g["status"].upper(), g["evidence"]) for g in gates],
                    ("Gate", "Requirement", "Status", "Evidence"))
        + "\n## Mastering summary\n\n"
        + _md_table([("Integrated (LUFS)", loud["before"]["integrated_lufs"], loud["after_loudnorm"]["integrated_lufs"], loud["after_ebur128"]["integrated_lufs"], loud["targets"]["integrated_lufs"]),
                     ("True peak (dBTP)", loud["before"]["true_peak_dbtp"], loud["after_loudnorm"]["true_peak_dbtp"], loud["after_ebur128"]["true_peak_dbtp"], f"≤ {loud['targets']['true_peak_dbtp']}"),
                     ("Loudness range (LU)", loud["before"]["loudness_range_lu"], loud["after_loudnorm"]["loudness_range_lu"], loud["after_ebur128"]["loudness_range_lu"], f"≤ {loud['targets']['loudness_range_lu']}")],
                    ("Measure", "Review MP4", "Master (loudnorm)", "Master (ebur128)", "Target"))
        + "\n## Label and advisory-warning review (assistant findings; not approval)\n\n"
        + _md_table([(r.subject, r.verdict, r.finding, "; ".join(r.evidence)) for r in metadata.label_reviews],
                    ("Subject", "Verdict", "Finding", "Evidence")),
        encoding="utf-8")
    files = {key: names[key] for key in ("cover", "post", "sources", "disclosure", "readiness", "manifest", "metadata")}
    package = {
        "schema": PACKAGE_SCHEMA, "created_at": datetime.now(timezone.utc).isoformat(), "prepared_by": metadata.prepared_by,
        "identity": manifest["identity"],
        "production": {k: manifest["production"].get(k) for k in ("production_id", "kind", "visual_result_sha256",
                                                                   "composition_sha256", "outline_sha256", "review_revision")},
        "master": {"file": MASTER_NAME, **{k: report["master"][k] for k in ("sha256", "bytes")},
                   "mastering_manifest": Path(report["master"]["mastering_manifest"]).name},
        "review_video": report["review_video"], "visual_spot_check": report["visual_spot_check"],
        "loudness": report["loudness"], "verification": report["verification"],
        "visual_approval": report["visual"]["visual_approval"], "automated_fact_check": fact_check,
        "post": {"title": metadata.title, "description": metadata.description, "hashtags": list(metadata.hashtags),
                 "cover_frame": metadata.cover.frame},
        "readiness": {"open_gates": [g["gate"] for g in blockers], "gates": gates},
        "files": {name: {"sha256": file_sha256(export_dir / name), "bytes": (export_dir / name).stat().st_size}
                  for name in [MASTER_NAME, "final-master.json", "mastering-report.json", *files.values()]},
        "publication": {"status": "not_authorized", "authorized_by": None, "authorized_at": None,
                        "note": "Set only by an explicit owner decision outside this tooling. Nothing was uploaded."},
    }
    (export_dir / names["package"]).write_text(json.dumps(package, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (export_dir / names["index"]).write_text(
        f"# Publication package: {metadata.title}\n\n**Not authorised for publication.** "
        f"{len(blockers)} readiness gates are open (see `{names['readiness']}`).\n\n"
        + _md_table([(MASTER_NAME, "Mastered MP4 (H.264 stream copied from the verified review; AAC mastered)"),
                     ("final-master.json", "Phase 4.4 mastering manifest (loudness, probes, checks)"),
                     ("mastering-report.json", "Preflight, binding, spot check, independent loudness and audio-content checks"),
                     (names["manifest"], "Prepared production manifest (byte copy)"),
                     (names["package"], "Provenance, verification results, file checksums, publication status"),
                     (names["post"], "Suggested title, description, hashtags and cover"),
                     (names["cover"], "Suggested cover frame"), (names["sources"], "Source references and claims"),
                     (names["disclosure"], "AI disclosure checklist"), (names["readiness"], "Publication readiness report"),
                     (names["metadata"], "Authored post metadata input")], ("File", "Contents")),
        encoding="utf-8")
    return package
