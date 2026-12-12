"""Prepare verified storyboard, narration and captions for the Remotion renderer.

Reads original production files (never modifies them) and writes
renderer/public/prepared/current/{render-manifest.json, narration.wav} (Git-ignored).
"""

import argparse
from pathlib import Path
from uuid import UUID

from studioflow_ai.narration import NarrationError
from studioflow_ai.render import DEFAULT_OUTPUT, RenderPreparationError, prepare_render_assets
from studioflow_ai.storage import DEFAULT_DATABASE, StorageError, WorkspaceRepository
from studioflow_ai.storyboard.service import StoryboardError, dumps, load_inputs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workspace", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--workflow-id", type=UUID, required=True)
    parser.add_argument("--script-id", type=UUID, required=True)
    parser.add_argument("--revision", type=int, required=True)
    parser.add_argument("--narration-fingerprint", required=True)
    parser.add_argument("--storyboard-execution", type=UUID, required=True)
    parser.add_argument("--caption-fingerprint", required=True)
    args = parser.parse_args(argv)
    try:
        with WorkspaceRepository(args.workspace, create=False) as repository:
            inputs = load_inputs(repository, args.data_dir, workflow_id=args.workflow_id,
                                 script_id=args.script_id, revision=args.revision,
                                 narration_fingerprint=args.narration_fingerprint)
        print(dumps(prepare_render_assets(args.data_dir, inputs,
                                          storyboard_execution_id=args.storyboard_execution,
                                          caption_fingerprint=args.caption_fingerprint, output=args.output)))
        return 0
    except (RenderPreparationError, StoryboardError, NarrationError, StorageError) as exc:
        print(dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
