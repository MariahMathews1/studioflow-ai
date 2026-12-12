"""Speech providers. Kokoro/PyTorch are imported lazily and only by KokoroNarrationProvider."""

from array import array
from dataclasses import dataclass
import math
import os
from pathlib import Path
import re
import sys
from typing import Protocol

from .contracts import ModelProvenance


KOKORO_REPO = "hexgrad/Kokoro-82M"
KOKORO_MODEL_FILE = "kokoro-v1_0.pth"
KOKORO_SAMPLE_RATE = 24_000


class NarrationError(Exception):
    """Fixed, safe messages; never include narration text, paths, or library errors."""

    message = "Narration generation failed."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)


class NarrationProviderError(NarrationError):
    message = "The speech provider failed to synthesize a segment. No narration was saved."


class NarrationModelMissingError(NarrationError):
    message = (
        "Kokoro is not installed or its model files are not in the local cache. "
        "Install the narration extra and run the separate download-model command first."
    )


@dataclass(frozen=True)
class SynthesizedSpeech:
    """Mono 16-bit little-endian PCM."""

    pcm: bytes
    sample_rate: int
    phonemes: str | None = None


class NarrationProvider(Protocol):
    def provenance(self) -> ModelProvenance: ...

    def synthesize(self, text: str, *, voice: str, speed: float) -> SynthesizedSpeech:
        """Synthesize exactly this text once, or raise NarrationProviderError."""
        ...


class FakeNarrationProvider:
    """Deterministic offline tone for tests: duration follows words at 150 WPM / speed."""

    def __init__(self, *, sample_rate: int = 8_000, fail_on_call: int | None = None,
                 words_per_minute: float = 150.0) -> None:
        self.sample_rate = sample_rate
        self.fail_on_call = fail_on_call
        self.words_per_minute = words_per_minute
        self.calls: list[tuple[str, str, float]] = []

    def provenance(self) -> ModelProvenance:
        return ModelProvenance(provider="fake", model="fake-tone", sample_rate=self.sample_rate,
                               is_fake=True)

    def synthesize(self, text: str, *, voice: str, speed: float) -> SynthesizedSpeech:
        self.calls.append((text, voice, speed))
        if self.fail_on_call is not None and len(self.calls) == self.fail_on_call:
            raise NarrationProviderError()
        seconds = len(text.split()) * 60 / (self.words_per_minute * speed)
        count = max(1, round(seconds * self.sample_rate))
        samples = array("h", (int(1000 * math.sin(2 * math.pi * 220 * i / self.sample_rate))
                              for i in range(count)))
        if samples.itemsize != 2:
            raise NarrationProviderError()
        if sys.byteorder != "little":
            samples.byteswap()
        return SynthesizedSpeech(samples.tobytes(), self.sample_rate, phonemes=None)


def _cached(repo_id: str, filename: str) -> Path | None:
    from huggingface_hub import try_to_load_from_cache

    found = try_to_load_from_cache(repo_id, filename)
    return Path(found) if isinstance(found, str) else None


def download_kokoro_model(voice: str, *, repo_id: str = KOKORO_REPO) -> list[str]:
    """The only networked narration operation: fetch open weights into the HF cache."""
    try:
        from huggingface_hub import hf_hub_download
    except ImportError:
        raise NarrationModelMissingError() from None
    files = ("config.json", KOKORO_MODEL_FILE, f"voices/{voice}.pt")
    return [hf_hub_download(repo_id, name) for name in files]


class KokoroNarrationProvider:
    """Local Kokoro-82M inference. Refuses to download: offline after download-model."""

    def __init__(self, *, voice: str, lang_code: str = "a", repo_id: str = KOKORO_REPO,
                 device: str | None = None, offline: bool = True) -> None:
        if not re.fullmatch(rf"{lang_code}[fm]_[a-z0-9]+", voice):
            raise NarrationError("The voice does not match the configured Kokoro language.")
        if offline:
            # Must be set before huggingface_hub is first imported in this process.
            os.environ["HF_HUB_OFFLINE"] = "1"
        try:
            from importlib.metadata import version

            import numpy
            self._version = version("kokoro")
            self._numpy = numpy
            files = [_cached(repo_id, name) for name in
                     ("config.json", KOKORO_MODEL_FILE, f"voices/{voice}.pt")]
        except ImportError:
            raise NarrationModelMissingError() from None
        if any(path is None for path in files):
            raise NarrationModelMissingError()
        self._model_path = files[1]
        self.lang_code = lang_code
        self.repo_id = repo_id
        self.device = device
        self._pipeline = None

    def _load(self):
        if self._pipeline is None:
            try:
                from kokoro import KPipeline

                self._pipeline = KPipeline(lang_code=self.lang_code, repo_id=self.repo_id,
                                           device=self.device)
            except Exception:  # noqa: BLE001 - third-party loader; expose a fixed message.
                raise NarrationModelMissingError() from None
        return self._pipeline

    def provenance(self) -> ModelProvenance:
        resolved = self._model_path.resolve()
        parts = self._model_path.parts
        revision = parts[parts.index("snapshots") + 1] if "snapshots" in parts else None
        # Hugging Face stores LFS blobs under their SHA-256; hash only if layout differs.
        digest = resolved.name if re.fullmatch(r"[0-9a-f]{64}", resolved.name) else None
        if digest is None:
            from hashlib import sha256
            with resolved.open("rb") as handle:
                digest = sha256(handle.read()).hexdigest()
        return ModelProvenance(
            provider="kokoro", model=self.repo_id, model_license="Apache-2.0",
            package_version=self._version, model_file=KOKORO_MODEL_FILE, model_revision=revision,
            # KPipeline selects CUDA when available, otherwise CPU (MPS only on request).
            model_sha256=digest, device=self.device or "auto", lang_code=self.lang_code,
            sample_rate=KOKORO_SAMPLE_RATE,
        )

    def synthesize(self, text: str, *, voice: str, speed: float) -> SynthesizedSpeech:
        pipeline = self._load()
        chunks, phonemes = [], []
        try:
            for result in pipeline(text, voice=voice, speed=speed):
                _graphemes, phoneme_text, audio = result
                if audio is None:
                    continue
                values = audio.detach().cpu().numpy() if hasattr(audio, "detach") else audio
                chunks.append(self._numpy.asarray(values, dtype=self._numpy.float32).reshape(-1))
                if phoneme_text:
                    phonemes.append(phoneme_text)
        except Exception:  # noqa: BLE001 - never leak library errors or narration text.
            raise NarrationProviderError() from None
        if not chunks:
            raise NarrationProviderError()
        np = self._numpy
        samples = np.clip(np.concatenate(chunks), -1.0, 1.0)
        pcm = (samples * 32767.0).round().astype("<i2").tobytes()
        return SynthesizedSpeech(pcm, KOKORO_SAMPLE_RATE, phonemes=" ".join(phonemes) or None)
