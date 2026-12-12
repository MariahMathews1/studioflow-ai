"""Phase 3.1 local narration. Importing this package never imports Kokoro or PyTorch."""

from .approval import (
    ApprovalDataError, ApprovalNotAllowedError, ApprovalRequiredError, ScriptMismatchError,
    find_approval, list_approvals, load_saved_script, record_approval, script_sha256,
)
from .contracts import (
    AI_NARRATION_NOTICE, ApprovalRecord, ModelProvenance, NarrationManifest, NarrationSettings,
    SegmentAudio, TimingReport,
)
from .providers import (
    FakeNarrationProvider, KokoroNarrationProvider, NarrationError, NarrationModelMissingError,
    NarrationProvider, NarrationProviderError, SynthesizedSpeech, download_kokoro_model,
)
from .service import (
    DEFAULT_SAMPLE_TEXT, ExistingOutputError, FFprobeError, generate_narration, generate_sample,
    load_narration, measure_duration, plan_narration, timing_report,
)

__all__ = [
    "AI_NARRATION_NOTICE", "ApprovalDataError", "ApprovalNotAllowedError", "ApprovalRecord",
    "ApprovalRequiredError", "DEFAULT_SAMPLE_TEXT", "ExistingOutputError", "FFprobeError",
    "FakeNarrationProvider", "KokoroNarrationProvider", "ModelProvenance", "NarrationError",
    "NarrationManifest", "NarrationModelMissingError", "NarrationProvider",
    "NarrationProviderError", "NarrationSettings", "ScriptMismatchError", "SegmentAudio",
    "SynthesizedSpeech", "TimingReport", "download_kokoro_model", "find_approval",
    "generate_narration", "generate_sample", "list_approvals", "load_narration", "load_saved_script",
    "measure_duration", "plan_narration", "record_approval", "script_sha256", "timing_report",
]
