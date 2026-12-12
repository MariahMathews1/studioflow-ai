"""Local synchronized captions from the approved narration (no paid APIs).

plan:            verify identity and show the caption plan (no model load, no writes)
download-model:  NETWORK, once: fetch the official Whisper base.en checkpoint
generate:        offline word recognition per measured segment -> captions.json + captions.srt
show:            inspect saved captions
"""

import argparse
from pathlib import Path
from uuid import UUID

from pydantic import ValidationError

from studioflow_ai.captions import (
    CaptionError, CaptionGrouping, CaptionStyle, WhisperRecognizer, download_whisper_model,
    generate_captions, load_track, plan_captions, summarize,
)
from studioflow_ai.captions.service import captions_root
from studioflow_ai.narration import NarrationError
from studioflow_ai.storage import DEFAULT_DATABASE, StorageError, WorkspaceRepository
from studioflow_ai.storyboard.service import StoryboardError, dumps, load_inputs


def whisper_recognizer(model_dir):
    return WhisperRecognizer(model_dir=model_dir)


def main(argv: list[str] | None = None, *, recognizer_factory=whisper_recognizer) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workspace", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--model-dir", type=Path, help="Whisper cache (default ~/.cache/whisper)")
    commands = parser.add_subparsers(dest="command", required=True)

    def identity(command):
        command.add_argument("--workflow-id", type=UUID, required=True)
        command.add_argument("--script-id", type=UUID, required=True)
        command.add_argument("--revision", type=int, required=True)
        command.add_argument("--narration-fingerprint", required=True)
        command.add_argument("--min-words", type=int, default=3)
        command.add_argument("--max-words", type=int, default=6)
        command.add_argument("--max-line-chars", type=int, default=24)

    identity(commands.add_parser("plan", help="Offline plan; no model load or writes"))
    commands.add_parser("download-model", help="NETWORK: fetch Whisper base.en once")
    generate = commands.add_parser("generate", help="Generate captions offline")
    identity(generate)
    generate.add_argument("--force", action="store_true", help="Regenerate (earlier output kept)")
    show = commands.add_parser("show", help="Inspect saved captions")
    identity(show)
    show.add_argument("--full", action="store_true", help="Print the complete captions.json")
    args = parser.parse_args(argv)

    try:
        if args.command == "download-model":
            print(dumps({"downloaded": download_whisper_model(args.model_dir),
                         "notice": "Model cached and SHA-256 verified; generate now runs offline."}))
            return 0
        try:
            grouping = CaptionGrouping(min_words=args.min_words, max_words=args.max_words,
                                       max_line_chars=args.max_line_chars)
        except ValidationError:
            print(dumps({"error": "ConfigurationError", "message": "Caption grouping limits are invalid."}))
            return 1
        style = CaptionStyle()
        with WorkspaceRepository(args.workspace, create=False) as repository:
            inputs = load_inputs(repository, args.data_dir, workflow_id=args.workflow_id,
                                 script_id=args.script_id, revision=args.revision,
                                 narration_fingerprint=args.narration_fingerprint)
        if args.command == "plan":
            payload = plan_captions(args.data_dir, inputs, grouping, style, model_dir=args.model_dir)
        elif args.command == "generate":
            track, directory, reused = generate_captions(
                args.data_dir, inputs, recognizer_factory(args.model_dir), grouping=grouping,
                style=style, force=args.force)
            payload = {"reused_existing": reused, **summarize(track, directory)}
        else:
            root = captions_root(args.data_dir, inputs)
            outputs = sorted((p.parent for p in root.glob("*/captions.json")),
                             key=lambda p: p.stat().st_mtime) if root.is_dir() else []
            if not outputs:
                payload = {"captions_root": str(root), "captions": None}
            else:
                track = load_track(outputs[-1])
                payload = (track.model_dump(mode="json") if args.full
                           else summarize(track, outputs[-1], limit=None))
        print(dumps(payload))
        return 0
    except (CaptionError, StoryboardError, NarrationError, StorageError) as exc:
        print(dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
