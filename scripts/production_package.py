"""Generic production mastering and publication package (Phase 5.5D). Nothing is uploaded or published.

  master   preflight (visual binding, revision + visual approval, review MP4 checks and
           audio content, rendered-still spot check), then two-pass loudness mastering
           with a video stream copy into data/publication/<project>/<production>/
  package  assemble the publication package from a verified master and authored metadata

Exit code 1 on any failed check or refusal. Publication authorisation is never set.
"""

import argparse
import json
from pathlib import Path

from studioflow_ai.render.master import MasteringError, MasteringSettings
from studioflow_ai.render.prepare import RenderPreparationError
from studioflow_ai.render.production_master import EXPORTS, master_production
from studioflow_ai.render.publication import PackageError, build_publication_package
from studioflow_ai.visual.review_edit import ReviewEditError


def main(argv: list[str] | None = None, *, spot_check=None) -> int:
    defaults = MasteringSettings()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    master = commands.add_parser("master")
    master.add_argument("--review-video", type=Path, required=True)
    master.add_argument("--manifest", type=Path, required=True, help="prepared production-manifest.json")
    master.add_argument("--visual-result", type=Path, required=True, help="result.json the production was prepared from")
    master.add_argument("--export-root", type=Path, default=EXPORTS)
    master.add_argument("--integrated", type=float, default=defaults.integrated_lufs)
    master.add_argument("--true-peak", type=float, default=defaults.true_peak_dbtp)
    master.add_argument("--lra", type=float, default=defaults.loudness_range_lu)
    master.add_argument("--skip-spot-check", action="store_true", help="skip rendered-still comparison (needs Node 22)")
    package = commands.add_parser("package")
    package.add_argument("--export-dir", type=Path, required=True)
    package.add_argument("--metadata", type=Path, required=True, help="studioflow.publication-metadata.v1 JSON")
    args = parser.parse_args(argv)
    try:
        if args.command == "master":
            options = {} if spot_check is None else {"spot_check": spot_check}
            if args.skip_spot_check:
                options["spot_check"] = None
            settings = MasteringSettings(integrated_lufs=args.integrated, true_peak_dbtp=args.true_peak, loudness_range_lu=args.lra)
            report = master_production(args.review_video, args.manifest, args.visual_result, export_root=args.export_root,
                                       settings=settings, **options)
            print(json.dumps({"status": report["status"], "export_directory": report["export_directory"],
                              "master": report["master"]["path"], "loudness": report["loudness"],
                              "failed_checks": [k for k, ok in report["verification"]["checks"].items() if not ok],
                              "approvals": report["approvals"]}, indent=2))
            return 0 if report["verification"]["passed"] else 1
        built = build_publication_package(args.export_dir, args.metadata)
        print(json.dumps({"export_directory": str(args.export_dir.resolve()), "files": list(built["files"]),
                          "open_gates": built["readiness"]["open_gates"], "publication": built["publication"]["status"]}, indent=2))
        return 0
    except (MasteringError, RenderPreparationError, ReviewEditError, PackageError, OSError) as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
