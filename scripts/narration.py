"""Local narration: plan, approve a saved script revision, voice sample, and full narration.

Only download-model uses the network (open Kokoro weights from Hugging Face). Other
commands run offline; sample/generate refuse to download. No paid APIs are used.
Script approval authorizes narration development only, never publication.
"""

import argparse
import json
from pathlib import Path
from uuid import UUID

from pydantic import ValidationError

from studioflow_ai.narration import (
    AI_NARRATION_NOTICE, DEFAULT_SAMPLE_TEXT, KokoroNarrationProvider, NarrationError,
    NarrationSettings, download_kokoro_model, generate_narration, generate_sample, list_approvals,
    plan_narration, record_approval,
)
from studioflow_ai.storage import DEFAULT_DATABASE, StorageError, WorkspaceRepository


def kokoro_provider(settings: NarrationSettings, device: str | None):
    return KokoroNarrationProvider(voice=settings.voice, device=device)


def main(argv: list[str] | None = None, *, provider_factory=kokoro_provider) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workspace", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    commands = parser.add_subparsers(dest="command", required=True)

    def script_args(command):
        command.add_argument("--workflow-id", type=UUID, required=True)
        command.add_argument("--script-id", type=UUID, required=True)
        command.add_argument("--revision", type=int, required=True)

    def voice_args(command, *, pause=True):
        command.add_argument("--voice", default="af_heart")
        command.add_argument("--speed", type=float, default=1.0)
        if pause:
            command.add_argument("--pause", type=float, default=0.25,
                                 help="Silence between segments in seconds")

    def model_args(command):
        command.add_argument("--device", choices=("cpu", "mps"),
                             help="Default: Kokoro chooses (CPU on a Mac). For mps also set "
                                  "PYTORCH_ENABLE_MPS_FALLBACK=1")

    plan = commands.add_parser("plan", help="Show the saved script narration plan (no model, no writes)")
    script_args(plan)
    voice_args(plan)
    approve = commands.add_parser("approve", help="Record owner approval of an exact script revision")
    script_args(approve)
    approve.add_argument("--approved-by", required=True)
    approve.add_argument("--notes")
    commands.add_parser("approvals", help="List recorded approvals").add_argument(
        "--project-id", type=UUID, required=True)
    download = commands.add_parser("download-model", help="NETWORK: fetch open Kokoro weights once")
    download.add_argument("--voice", default="af_heart")
    sample = commands.add_parser("sample", help="Generate a short voice sample (offline)")
    voice_args(sample, pause=False)
    model_args(sample)
    sample.add_argument("--text", default=DEFAULT_SAMPLE_TEXT)
    generate = commands.add_parser("generate", help="Generate complete narration (offline)")
    script_args(generate)
    voice_args(generate)
    model_args(generate)
    generate.add_argument("--force", action="store_true",
                          help="Regenerate even if identical narration exists (old output kept)")
    args = parser.parse_args(argv)

    try:
        settings = NarrationSettings(voice=getattr(args, "voice", "af_heart"),
                                     speed=float(getattr(args, "speed", 1.0)),
                                     pause_seconds=float(getattr(args, "pause", 0.25)))
    except (ValidationError, ValueError):
        print(json.dumps({"error": "ConfigurationError",
                          "message": "Voice, speed (0.5–2.0), or pause (0–2 s) is invalid."}))
        return 1
    try:
        if args.command == "download-model":
            files = download_kokoro_model(settings.voice)
            payload = {"downloaded": files, "notice": "Open-weight model files cached. "
                       "sample/generate now run offline (HF_HUB_OFFLINE=1)."}
        elif args.command == "sample":
            payload = generate_sample(args.data_dir, provider_factory(settings, args.device),
                                      settings, text=args.text)
        else:
            with WorkspaceRepository(args.workspace, create=False) as repository:
                payload = run_workspace_command(args, repository, settings, provider_factory)
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    except (NarrationError, StorageError) as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1


def run_workspace_command(args, repository, settings, provider_factory) -> dict:
    if args.command == "approvals":
        return {"approvals": [record.model_dump(mode="json")
                              for record in list_approvals(args.data_dir, args.project_id)]}
    ids = {"workflow_id": args.workflow_id, "script_id": args.script_id, "revision": args.revision}
    if args.command == "plan":
        return plan_narration(repository, args.data_dir, settings=settings, **ids)
    if args.command == "approve":
        record, created = record_approval(repository, args.data_dir, approved_by=args.approved_by,
                                          notes=args.notes, **ids)
        return {"approval": record.model_dump(mode="json"), "created": created,
                "authorizes": "narration development only; publication is not authorized"}
    manifest, directory, reused = generate_narration(
        repository, args.data_dir, provider_factory(settings, args.device), settings=settings,
        force=args.force, **ids)
    return {
        "reused_existing": reused, "narration_directory": str(directory.resolve()),
        "narration_file": str((directory / manifest.narration_file).resolve()),
        "manifest_file": str((directory / "narration.json").resolve()),
        "segments": len(manifest.segments), "voice": manifest.settings.voice,
        "speed": manifest.settings.speed, "model": manifest.model.model,
        "timing": manifest.timing.model_dump(mode="json", exclude={"schema_version"}),
        "notice": AI_NARRATION_NOTICE,
    }


if __name__ == "__main__":
    raise SystemExit(main())
