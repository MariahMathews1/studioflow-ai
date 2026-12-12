"""Word-timestamp recognizers. Whisper/PyTorch are imported only inside WhisperRecognizer."""

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
from typing import Protocol

from .contracts import RecognizerProvenance


WHISPER_MODEL = "base.en"
# The official download URL embeds the file's SHA-256; whisper verifies it too.
WHISPER_BASE_EN_SHA256 = "25a8566e1d0c1e2231d1c762132cd20e0f96a85d16145c3a00adf5d1ac670ead"
# Spelling hints only; the approved script remains the caption text.
GLOSSARY_PROMPT = "G-code, G1, Klipper, Marlin, XYZ, firmware, stepper motor, slicer, extrusion."


class CaptionError(Exception):
    """Fixed, safe messages; never include transcripts, paths, or library errors."""

    message = "Caption generation failed."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)


class RecognizerError(CaptionError):
    message = "Speech recognition failed for a narration segment. No captions were saved."


class RecognizerModelMissingError(CaptionError):
    message = ("Whisper is not installed or the base.en model is not cached with the expected "
               "SHA-256. Install the captions extra and run the separate download-model command.")


@dataclass(frozen=True)
class RecognizedWord:
    text: str
    start: float  # Seconds from the start of the recognized audio file.
    end: float
    probability: float | None


class WordRecognizer(Protocol):
    def provenance(self) -> RecognizerProvenance: ...

    def recognize(self, audio: Path) -> list[RecognizedWord]:
        """Recognize one file once, or raise RecognizerError."""
        ...


class FakeRecognizer:
    """Offline test double: returns configured words per audio file name."""

    def __init__(self, words: Callable[[Path], list[RecognizedWord]], *, fail_on: str | None = None):
        self._words = words
        self.fail_on = fail_on
        self.calls: list[Path] = []

    def provenance(self) -> RecognizerProvenance:
        return RecognizerProvenance(provider="fake", model="fake-words", is_fake=True)

    def recognize(self, audio: Path) -> list[RecognizedWord]:
        self.calls.append(audio)
        if self.fail_on is not None and audio.name == self.fail_on:
            raise RecognizerError()
        return list(self._words(audio))


def whisper_cache_dir() -> Path:
    default = Path.home() / ".cache"
    return Path(os.getenv("XDG_CACHE_HOME", default)) / "whisper"


def _verified_model_file(directory: Path) -> Path | None:
    path = directory / f"{WHISPER_MODEL}.pt"
    if not path.is_file():
        return None
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return path if digest.hexdigest() == WHISPER_BASE_EN_SHA256 else None


def download_whisper_model(directory: Path | None = None) -> str:
    """The only networked caption operation: fetch the official base.en checkpoint."""
    try:
        import whisper
    except ImportError:
        raise RecognizerModelMissingError() from None
    root = Path(directory or whisper_cache_dir())
    # _download verifies the SHA-256 embedded in the official URL.
    path = whisper._download(whisper._MODELS[WHISPER_MODEL], str(root), False)
    if _verified_model_file(root) is None:
        raise RecognizerModelMissingError()
    return path


class WhisperRecognizer:
    """Local base.en inference on CPU. Refuses to run unless the verified model is cached."""

    def __init__(self, *, model_dir: Path | None = None, device: str = "cpu") -> None:
        self.model_dir = Path(model_dir or whisper_cache_dir())
        self.device = device
        from importlib.metadata import PackageNotFoundError, version
        try:
            self._version = version("openai-whisper")
        except PackageNotFoundError:
            raise RecognizerModelMissingError() from None
        # Verified before load_model: whisper would otherwise download a missing file.
        if _verified_model_file(self.model_dir) is None:
            raise RecognizerModelMissingError()
        self._model = None

    def _decoding(self) -> dict:
        return {"temperature": 0.0, "word_timestamps": True, "condition_on_previous_text": False,
                "initial_prompt": GLOSSARY_PROMPT, "fp16": False, "language": "en"}

    def provenance(self) -> RecognizerProvenance:
        decoding = self._decoding()
        decoding.pop("language")
        return RecognizerProvenance(
            provider="openai-whisper", model=WHISPER_MODEL, model_license="MIT",
            package_version=self._version, model_file=f"{WHISPER_MODEL}.pt",
            model_sha256=WHISPER_BASE_EN_SHA256, device=self.device, decoding=decoding,
        )

    def recognize(self, audio: Path) -> list[RecognizedWord]:
        try:
            import whisper

            if self._model is None:
                self._model = whisper.load_model(WHISPER_MODEL, device=self.device,
                                                 download_root=str(self.model_dir))
            result = whisper.transcribe(self._model, str(audio), verbose=None, **self._decoding())
            return [RecognizedWord(str(word["word"]).strip(), float(word["start"]), float(word["end"]),
                                   float(word["probability"]) if word.get("probability") is not None else None)
                    for segment in result.get("segments", ()) for word in segment.get("words", ())
                    if str(word.get("word", "")).strip()]
        except Exception:  # noqa: BLE001 - never leak transcripts or library errors.
            raise RecognizerError() from None
