"""Master the rendered review MP4: two-pass loudness normalization, video stream copy.

Writes data/renderer/out/pilot-mastered.mp4 and pilot-mastered.json (Git-ignored) by
default. The review MP4 is never modified. The result stays pending final owner
review and publication approval; nothing is published. Exit code 1 if any
verification check fails.
"""

import argparse
import json
from pathlib import Path

from studioflow_ai.render.master import (
    DEFAULT_INPUT, DEFAULT_OUTPUT, DEFAULT_RENDER_MANIFEST, MasteringError, MasteringSettings, master_video,
)


def main(argv: list[str] | None = None) -> int:
    defaults = MasteringSettings()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--render-manifest", type=Path, default=DEFAULT_RENDER_MANIFEST)
    parser.add_argument("--integrated", type=float, default=defaults.integrated_lufs, help="target LUFS")
    parser.add_argument("--true-peak", type=float, default=defaults.true_peak_dbtp, help="target dBTP")
    parser.add_argument("--lra", type=float, default=defaults.loudness_range_lu, help="loudness range target LU")
    parser.add_argument("--true-peak-margin", type=float, default=defaults.true_peak_margin_db)
    parser.add_argument("--audio-bitrate", default=defaults.audio_bitrate)
    parser.add_argument("--force", action="store_true", help="replace an existing mastered output")
    args = parser.parse_args(argv)
    settings = MasteringSettings(integrated_lufs=args.integrated, true_peak_dbtp=args.true_peak,
                                 loudness_range_lu=args.lra, true_peak_margin_db=args.true_peak_margin,
                                 audio_bitrate=args.audio_bitrate)
    try:
        manifest = master_video(args.input, args.output, args.render_manifest, settings, force=args.force)
    except MasteringError as exc:
        print(json.dumps({"error": "MasteringError", "message": str(exc)}, indent=2))
        return 1
    print(json.dumps({
        "status": manifest["status"], "output": manifest["output"]["path"],
        "manifest": str(Path(manifest["output"]["path"]).with_suffix(".json")),
        "loudness_before": manifest["loudness"]["before"], "loudness_after": manifest["loudness"]["after"],
        "normalization_type": manifest["loudness"]["normalization_type"],
        "failed_checks": [k for k, ok in manifest["verification"]["checks"].items() if not ok],
        "publication": manifest["publication"]["status"],
    }, indent=2))
    return 0 if manifest["verification"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
