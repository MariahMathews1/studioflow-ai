"""Renderer asset preparation (Phase 4.1) and final mastering/export (Phase 4.4)."""

from .master import MASTER_SCHEMA, MasteringError, MasteringSettings, SoundtrackSpec, master_video
from .production import PRODUCTION_SCHEMA, prepare_production
from .prepare import (
    DEFAULT_OUTPUT, MANIFEST_SCHEMA, RenderPreparationError, build_manifest, prepare_render_assets,
    verify_identity,
)

__all__ = ["DEFAULT_OUTPUT", "MANIFEST_SCHEMA", "MASTER_SCHEMA", "MasteringError", "MasteringSettings", "PRODUCTION_SCHEMA", "prepare_production",
           "RenderPreparationError", "SoundtrackSpec", "build_manifest", "master_video", "prepare_render_assets",
           "verify_identity"]
