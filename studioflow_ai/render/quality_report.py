"""Consolidated local visual-quality report for a prepared production (Phase 5.6B.2).

Combines, read-only:

1. animation-aware collision findings (`visual/collisions.py`);
2. composition motion findings (`visual/motion_checks.py`);
3. optionally, rendered motion and flash findings from the MP4 (`motion_diagnostics.py`);
4. optionally, the stored creative warnings versus the current heuristics
   (before and after);
5. optionally, a whole-film contact sheet;
6. narration pacing, reading/hierarchy and explicitly bound continuity heuristics.

Every finding carries a severity, a confidence, the scene, beats and elements,
global frame ranges, a reason and a suggested correction. Findings are
advisory: nothing is changed, and no structural verdict is altered.
"""

from collections import Counter
from datetime import datetime, timezone
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path

from studioflow_ai.visual.collisions import collision_findings
from studioflow_ai.visual.motion_checks import composition_motion_findings
from studioflow_ai.visual.creative_checks import CreativeThresholds, creative_findings
from .contact_sheet import build_contact_sheet
from .motion_diagnostics import analyse_video, load_manifest

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}
REPORT_SCHEMA = "studioflow.quality-report.v1"


class QualityReportError(ValueError):
    pass


def _beats_between(manifest: dict, start: float, end: float) -> list[str]:
    return [b["beat_id"] for s in manifest["scenes"] for b in s["beats"]
            if b["start_frame"] < max(end, start + 1) and start < b["end_frame"]]


def _globalise(manifest: dict, finding: dict, source: str) -> dict:
    scene_start = next(s["start_frame"] for s in manifest["scenes"] if s["scene_id"] == finding["scene_id"])
    a, b = finding["scene_frames"]
    frames = [int(scene_start + a), int(scene_start + b + 0.999)]
    row = {k: v for k, v in finding.items() if k != "scene_frames"}
    return {"source": source, **row, "frames": frames, "beat_ids": _beats_between(manifest, *frames)}


def creative_warning_comparison(visual_result: Path) -> dict:
    """Stored warnings (as generated) against the current heuristics, without writing anything."""
    from studioflow_ai.visual.agent import VisualCompositionRequest
    from studioflow_ai.visual.service import load_result
    from studioflow_ai.visual.warnings import COMPUTED_CODES, creative_warnings
    result = load_result(Path(visual_result))
    request = VisualCompositionRequest.model_validate_json((Path(visual_result).parent / "request.json").read_text("utf-8"))
    stored = Counter(w.code for w in result.creative_warnings)
    current = Counter(w.code for w in creative_warnings(result.composition, request))
    current.update(w.code for w in result.creative_warnings if w.code not in COMPUTED_CODES)  # not recomputable
    return {"stored": dict(sorted(stored.items())), "current": dict(sorted(current.items())),
            "changed": {code: [stored.get(code, 0), current.get(code, 0)] for code in sorted(set(stored) | set(current))
                        if stored.get(code, 0) != current.get(code, 0)}}


def build_quality_report(manifest_file: Path, output_dir: Path, *, video: Path | None = None,
                         visual_result: Path | None = None, contact_sheet_per_beat: int | None = None,
                         creative_thresholds: CreativeThresholds | None = None) -> dict:
    manifest_file, output_dir = Path(manifest_file), Path(output_dir)
    if output_dir.exists():
        raise QualityReportError("The output folder already exists; nothing was overwritten.")
    if contact_sheet_per_beat is not None and video is None:
        raise QualityReportError("A contact sheet needs --video.")
    manifest, composition, outline = load_manifest(manifest_file)
    findings = [_globalise(manifest, f, "collision") for f in collision_findings(composition, outline)]
    findings += [_globalise(manifest, f, "composition_motion") for f in composition_motion_findings(composition, outline)]
    rendered = None
    if video is not None:
        rendered = analyse_video(Path(video), manifest_file)
        findings += [{"source": "rendered_motion", **f, "beat_ids": [f["beat_id"]] if "beat_id" in f else []}
                     for f in rendered["findings"]]
    comparison = None
    bindings = []
    continuity_status = "not_available: supply a scene-sequence visual result with intact history"
    if visual_result is not None:
        result = json.loads(Path(visual_result).read_text("utf-8"))
        if result["composition"] != manifest["visual"]["composition"]:
            raise QualityReportError("The visual result is not the composition of this production.")
        comparison = creative_warning_comparison(Path(visual_result))
        if result.get("provider") == "scene_sequence":
            from studioflow_ai.visual.review_edit import verify_base
            base = verify_base(Path(visual_result))
            store = base["store"]
            attempts = store.attempts()
            results = [r for _, _, r, _ in attempts if r is not None]
            results += [r for _, _, r in store.repairs(attempts) if r is not None]
            selected = set(base["selection"])
            bindings = [{"scene_id": r.scene.scene_id, "object_key": b.object_key, "element_id": b.element_id}
                        for r in results if str(r.attempt_id) in selected for b in r.object_bindings]
            continuity_status = "explicit selected-scene bindings" if bindings else "no explicit recurring-object bindings"
    thresholds = creative_thresholds or CreativeThresholds()
    findings += [_globalise(manifest, f, "creative") for f in creative_findings(
        composition, outline, manifest, bindings=bindings, thresholds=thresholds)]
    findings.sort(key=lambda f: (SEVERITY_ORDER[f["severity"]], f["frames"][0], f["code"]))
    for n, finding in enumerate(findings, start=1):
        finding["id"] = f"Q{n:03d}"
        finding["timestamp_seconds"] = [round(f / manifest["video"]["fps"], 3) for f in finding["frames"]]
    output_dir.mkdir(parents=True)
    sheet = None
    if contact_sheet_per_beat is not None:
        sheet = build_contact_sheet(Path(video), manifest_file, output_dir / "contact-sheet", per_beat=contact_sheet_per_beat)
    report = {
        "schema": REPORT_SCHEMA, "created_at": datetime.now(timezone.utc).isoformat(), "mode": "read_only",
        "identity": manifest["identity"], "production_id": manifest["production"]["production_id"],
        "inputs": {"manifest": {"path": str(manifest_file.resolve()), "sha256": sha256(manifest_file.read_bytes()).hexdigest()},
                   "video": None if video is None else {"path": str(Path(video).resolve()),
                                                       "sha256": sha256(Path(video).read_bytes()).hexdigest()},
                   "visual_result": None if visual_result is None else str(Path(visual_result).resolve())},
        "summary": {"by_severity": dict(Counter(f["severity"] for f in findings)),
                    "by_code": dict(sorted(Counter(f["code"] for f in findings).items())),
                    "actionable_by_source": dict(Counter(f["source"] for f in findings if f["severity"] != "info")),
                    "actionable": sum(f["severity"] != "info" for f in findings)},
        "creative_warnings": comparison,
        "creative_diagnostics": {"thresholds": asdict(thresholds), "continuity_metadata": continuity_status,
                                 "bound_objects": len(bindings), "caption_sync_status": manifest.get("captions", {}).get("sync_status", "unknown")},
        "rendered": None if rendered is None else {k: rendered[k] for k in ("frames", "thresholds", "luminance_range",
                                                                            "expected_events")},
        "contact_sheet": None if sheet is None else {"directory": "contact-sheet", "pages": sheet["pages"],
                                                     "tiles": len(sheet["tiles"])},
        "findings": findings,
        "note": "Advisory diagnostics. Verify every finding on rendered frames before editing (review_edit).",
    }
    (output_dir / "quality-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (output_dir / "quality-report.md").write_text(markdown(report), encoding="utf-8")
    return report


def _esc(value) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def markdown(report: dict) -> str:
    lines = [f"# Visual quality report: production {report['production_id']}", "",
             f"Generated {report['created_at']} (read-only, advisory). Actionable findings: "
             f"**{report['summary']['actionable']}**; by severity: {report['summary']['by_severity'] or 'none'}.", ""]
    if report["creative_warnings"]:
        lines += ["## Creative warnings: stored vs current heuristics", "", "| Code | Stored | Current |", "| --- | --- | --- |"]
        cw = report["creative_warnings"]
        for code in sorted(set(cw["stored"]) | set(cw["current"])):
            lines.append(f"| {code} | {cw['stored'].get(code, 0)} | {cw['current'].get(code, 0)} |")
        lines.append("")
    if report["rendered"]:
        r = report["rendered"]
        lines += ["## Rendered video", "", f"{r['frames']} frames; full-frame relative luminance {r['luminance_range']}; "
                  f"expected events: {r['expected_events'] or 'none'}.", ""]
    if report["contact_sheet"]:
        cs = report["contact_sheet"]
        lines += ["## Contact sheet", "", f"{cs['tiles']} tiles: " + ", ".join(f"`contact-sheet/{p}`" for p in cs["pages"]), ""]
    actionable = [f for f in report["findings"] if f["severity"] != "info"]
    lines += ["## Findings", ""]
    if actionable:
        lines += ["| ID | Severity | Confidence | Code | Scene / beats | Elements | Frames | Seconds | Reason | Suggested correction |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for f in actionable:
            lines.append(f"| {f['id']} | {f['severity']} | {f['confidence']} | {f['code']} | {f['scene_id']} / "
                         f"{', '.join(f['beat_ids'])} | {', '.join(dict.fromkeys(f['element_ids'])) or '-'} | {f['frames'][0]}-{f['frames'][1]} | "
                         f"{f.get('timestamp_seconds', [])} | {_esc(f['reason'])} | {_esc(f['suggestion'])} |")
    else:
        lines.append("No actionable findings.")
    info = Counter(f["code"] for f in report["findings"] if f["severity"] == "info")
    if info:
        lines += ["", "Informational (expected or intentional): " + ", ".join(f"{k} {v}" for k, v in sorted(info.items())) + "."]
    return "\n".join(lines) + "\n"
