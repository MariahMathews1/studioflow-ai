"""Phase 3.3 local synchronized captions. Importing never loads Whisper or PyTorch."""

from .alignment import align_segment, build_captions, group_words, normalize, script_tokens, to_srt, wrap
from .contracts import (
    AlignmentWarning, Caption, CaptionGrouping, CaptionStyle, CaptionTrack, CaptionWord,
    RecognizerProvenance, SegmentAlignment,
)
from .recognizer import (
    CaptionError, FakeRecognizer, RecognizedWord, RecognizerError, RecognizerModelMissingError,
    WhisperRecognizer, WordRecognizer, download_whisper_model, whisper_cache_dir,
)
from .service import ExistingCaptionsError, generate_captions, load_track, plan_captions, summarize

__all__ = [
    "AlignmentWarning", "Caption", "CaptionError", "CaptionGrouping", "CaptionStyle", "CaptionTrack",
    "CaptionWord", "ExistingCaptionsError", "FakeRecognizer", "RecognizedWord", "RecognizerError",
    "RecognizerModelMissingError", "RecognizerProvenance", "SegmentAlignment", "WhisperRecognizer",
    "WordRecognizer", "align_segment", "build_captions", "download_whisper_model",
    "generate_captions", "group_words", "load_track", "normalize", "plan_captions", "script_tokens",
    "summarize", "to_srt", "whisper_cache_dir", "wrap",
]
