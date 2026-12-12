"""Versioned offline review edits of a completed visual composition (Phase 5.5C).

  plan     dry run: apply, validate (Python + renderer TypeScript), write nothing
  accept   write a new append-only revision, only if the dry run validates
  approve  record the owner's visual approval of one revision (never publication)
  inspect  list revisions of a scene operation with integrity status

No provider, credential or spending ledger is ever touched.
"""

import argparse
import json
from pathlib import Path

from studioflow_ai.visual.review_edit import (ReviewEditError, accept_review_edit, approve_visuals, inspect_revisions,
                                              plan_review_edit)
from studioflow_ai.visual.service import CompositionStorageError


def main(argv: list[str] | None = None, *, ts_validator=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "accept"):
        command = commands.add_parser(name)
        command.add_argument("--base-result", type=Path, required=True,
                             help="result.json of a current scene assembly or of an earlier review revision")
        command.add_argument("--edits", type=Path, required=True, help="studioflow.review-edit.v1 JSON")
    approve = commands.add_parser("approve")
    approve.add_argument("--revision-result", type=Path, required=True)
    approve.add_argument("--approved-by", required=True)
    approve.add_argument("--notes", default="")
    inspect = commands.add_parser("inspect")
    inspect.add_argument("--operation-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    options = {"ts_validator": ts_validator} if ts_validator else {}
    try:
        if args.command == "plan":
            report, _ = plan_review_edit(args.base_result, args.edits, **options)
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 0 if report["status"] == "validated" else 1
        if args.command == "accept":
            report = accept_review_edit(args.base_result, args.edits, **options)
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 0 if report["accepted"] else 1
        if args.command == "approve":
            print(json.dumps(approve_visuals(args.revision_result, args.approved_by, args.notes), indent=2))
            return 0
        print(json.dumps(inspect_revisions(args.operation_dir), indent=2))
        return 0
    except (ReviewEditError, CompositionStorageError, OSError) as exc:
        print(json.dumps({"error": type(exc).__name__, "code": getattr(exc, "code", None), "message": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
