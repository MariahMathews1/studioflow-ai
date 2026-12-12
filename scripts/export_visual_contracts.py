"""Export the visual composition contracts derived from studioflow_ai/visual.

Writes (all generated, all committed):
  contracts/visual/component-catalog.v1.json      catalog for the renderer and future agent prompt
  contracts/visual/visual-composition.v1.schema.json   JSON Schema of a composition
  contracts/visual/storyboard-outline.v1.schema.json   JSON Schema of the validation outline
  renderer/src/composition/schema.generated.ts    Zod schema for the renderer

--check exits 1 (writing nothing) when any file differs from what the models produce.
"""

import argparse
import json
from pathlib import Path
import sys

from studioflow_ai.visual.catalog import catalog_document, composition_json_schema, outline_json_schema
from studioflow_ai.visual.tsgen import generate_zod


ROOT = Path(__file__).resolve().parents[1]


def _json(value: object) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def artifacts() -> dict[Path, str]:
    return {
        ROOT / "contracts/visual/component-catalog.v1.json": _json(catalog_document()),
        ROOT / "contracts/visual/visual-composition.v1.schema.json": _json(composition_json_schema()),
        ROOT / "contracts/visual/storyboard-outline.v1.schema.json": _json(outline_json_schema()),
        ROOT / "renderer/src/composition/schema.generated.ts": generate_zod(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if generated files are stale; write nothing")
    args = parser.parse_args(argv)
    stale = []
    for path, content in artifacts().items():
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current == content:
            continue
        stale.append(path.relative_to(ROOT).as_posix())
        if not args.check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    if args.check:
        print("stale: " + ", ".join(stale) if stale else "visual contracts are up to date")
        return 1 if stale else 0
    print("wrote: " + ", ".join(stale) if stale else "visual contracts are up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
