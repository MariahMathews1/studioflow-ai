"""Prepare a verified production render (Phase 5.5B): composition + storyboard + narration + captions.

Reads original production files (never modifies them) and writes
renderer/public/prepared/productions/<project_id>/<production_id>/
{production-manifest.json, narration.wav} (Git-ignored). The pilot's
prepared/current folder is never touched.
"""

import argparse
from pathlib import Path
from uuid import UUID

from studioflow_ai.narration import NarrationError
from studioflow_ai.render import RenderPreparationError, prepare_production
from studioflow_ai.render.production import PUBLIC_DIR, ide_review_copy, render_review_range, review_window, verify_review_video
from studioflow_ai.storage import DEFAULT_DATABASE, StorageError, WorkspaceRepository
from studioflow_ai.storyboard.service import StoryboardError, dumps, load_inputs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workspace", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--public-dir", type=Path, default=PUBLIC_DIR)
    parser.add_argument("--workflow-id", type=UUID, required=True)
    parser.add_argument("--script-id", type=UUID, required=True)
    parser.add_argument("--revision", type=int, required=True)
    parser.add_argument("--narration-fingerprint", required=True)
    parser.add_argument("--storyboard-execution", type=UUID, required=True)
    parser.add_argument("--caption-fingerprint", required=True)
    parser.add_argument("--visual-result", type=Path, required=True,
                        help="Saved visual result.json: a scene assembly or a single composition execution")
    args = parser.parse_args(argv)
    return run(args)


def verify_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FFprobe verification of a rendered production review MP4.")
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        print(dumps(verify_review_video(args.video, args.manifest)))
        return 0
    except RenderPreparationError as exc:
        print(dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1


def ide_copy_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verified MP3-audio playback copy for editor previews without AAC.")
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        print(dumps(ide_review_copy(args.video, args.output, args.manifest)))
        return 0
    except RenderPreparationError as exc:
        print(dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1


def run(args) -> int:
    try:
        with WorkspaceRepository(args.workspace, create=False) as repository:
            inputs = load_inputs(repository, args.data_dir, workflow_id=args.workflow_id, script_id=args.script_id,
                                 revision=args.revision, narration_fingerprint=args.narration_fingerprint)
        print(dumps(prepare_production(args.data_dir, inputs, visual_result=args.visual_result,
                                       storyboard_execution_id=args.storyboard_execution,
                                       caption_fingerprint=args.caption_fingerprint, public_dir=args.public_dir)))
        return 0
    except (RenderPreparationError, StoryboardError, NarrationError, StorageError) as exc:
        print(dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1


def frames_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Review window for scenes, beats or a frame range of a prepared production.")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--scene", action="append", default=[])
    parser.add_argument("--beat", action="append", default=[])
    parser.add_argument("--frames", help="inclusive range, e.g. 1118-1584")
    parser.add_argument("--render", type=Path, help="render only this window to a NEW MP4 (Node 22 on PATH)")
    args = parser.parse_args(argv)
    try:
        frames = tuple(int(v) for v in args.frames.split("-", 1)) if args.frames else None
        window = review_window(args.manifest, args.scene, args.beat, frames)
        if args.render:
            window = {**window, "rendered": render_review_range(window, args.render)}
        print(dumps(window))
        return 0
    except (RenderPreparationError, ValueError, OSError, KeyError) as exc:
        print(dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["verify"]:
        raise SystemExit(verify_main(sys.argv[2:]))
    if sys.argv[1:2] == ["frames"]:
        raise SystemExit(frames_main(sys.argv[2:]))
    if sys.argv[1:2] == ["ide-copy"]:
        raise SystemExit(ide_copy_main(sys.argv[2:]))
    raise SystemExit(main())
