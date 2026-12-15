"""Local visual-quality diagnostics and review tools (Phase 5.6B.2). Read-only and advisory.

  contact-sheet  whole-film contact sheet (PNG pages and index.json) for any prepared production
  report         consolidated quality report: animation-aware collisions, composition motion,
                 optional rendered motion and flash checks, stored vs current creative warnings,
                 and an optional contact sheet

Output goes to a new folder (default data/renderer/out/productions/<project>/<production>/review/
<kind>-<UTC timestamp>/). Existing folders are never overwritten and no production file is changed.
Exit code 1 on any refusal or error.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from studioflow_ai.render.contact_sheet import ContactSheetError, build_contact_sheet
from studioflow_ai.render.frame_analysis import FrameAnalysisError
from studioflow_ai.render.motion_diagnostics import MotionDiagnosticsError
from studioflow_ai.visual.creative_checks import CreativeThresholds
from studioflow_ai.render.quality_report import QualityReportError, build_quality_report

OUT = Path("data/renderer/out/productions")


def default_output(manifest_file: Path, kind: str, root: Path = OUT) -> Path:
    manifest = json.loads(Path(manifest_file).read_text("utf-8"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return root / manifest["identity"]["project_id"] / manifest["production"]["production_id"] / "review" / f"{kind}-{stamp}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    sheet = commands.add_parser("contact-sheet")
    sheet.add_argument("--video", type=Path, required=True)
    sheet.add_argument("--manifest", type=Path, required=True, help="prepared production-manifest.json")
    density = sheet.add_mutually_exclusive_group()
    density.add_argument("--per-beat", type=int, default=2, help="frames sampled per beat (default 2)")
    density.add_argument("--every", type=int, help="sample every N frames instead (scene starts always included)")
    sheet.add_argument("--columns", type=int, default=6)
    sheet.add_argument("--rows", type=int, default=6, help="rows per page")
    sheet.add_argument("--output-dir", type=Path)
    report = commands.add_parser("report")
    report.add_argument("--manifest", type=Path, required=True, help="prepared production-manifest.json")
    report.add_argument("--video", type=Path, help="rendered MP4 for rendered motion and flash checks")
    report.add_argument("--visual-result", type=Path, help="result.json, to compare stored and current warnings")
    report.add_argument("--contact-sheet-per-beat", type=int, help="also build a contact sheet (needs --video)")
    report.add_argument("--output-dir", type=Path)
    report.add_argument("--creative-thresholds", type=Path, help="JSON overrides for documented creative heuristics")
    args = parser.parse_args(argv)
    try:
        if args.command == "contact-sheet":
            output = args.output_dir or default_output(args.manifest, "contact-sheet")
            index = build_contact_sheet(args.video, args.manifest, output, per_beat=args.per_beat, every=args.every,
                                        columns=args.columns, rows_per_page=args.rows)
            print(json.dumps({"output_directory": str(output.resolve()), "pages": index["pages"],
                              "tiles": len(index["tiles"])}, indent=2))
            return 0
        output = args.output_dir or default_output(args.manifest, "quality")
        thresholds = CreativeThresholds(**json.loads(args.creative_thresholds.read_text("utf-8"))) if args.creative_thresholds else None
        built = build_quality_report(args.manifest, output, video=args.video, visual_result=args.visual_result,
                                     contact_sheet_per_beat=args.contact_sheet_per_beat, creative_thresholds=thresholds)
        print(json.dumps({"output_directory": str(output.resolve()), "summary": built["summary"],
                          "creative_warnings": built["creative_warnings"] and built["creative_warnings"]["changed"],
                          "contact_sheet": built["contact_sheet"]}, indent=2))
        return 0
    except (ContactSheetError, QualityReportError, MotionDiagnosticsError, FrameAnalysisError,
            OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
