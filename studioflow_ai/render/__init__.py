"""Phase 4.1 renderer asset preparation (no rendering happens in Python)."""

from .prepare import (
    DEFAULT_OUTPUT, MANIFEST_SCHEMA, RenderPreparationError, build_manifest, prepare_render_assets,
    verify_identity,
)

__all__ = ["DEFAULT_OUTPUT", "MANIFEST_SCHEMA", "RenderPreparationError", "build_manifest",
           "prepare_render_assets", "verify_identity"]
