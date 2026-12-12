"""Caption contracts: style, grouping, word timings, provenance, warnings, track."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, ConfigDict, Field, model_validator

from studioflow_ai.models import ContractModel, NonEmptyText, PositiveInteger
from studioflow_ai.storyboard.contracts import ChannelStyle, HexColor, Rect


Seconds = Annotated[float, Field(ge=0, strict=True)]
Frame = Annotated[int, Field(ge=0, strict=True)]
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Probability = Annotated[float, Field(ge=0, le=1, strict=True)]
TOLERANCE = 1e-6


class CaptionStyle(ContractModel):
    """Planned Remotion styling; the caption area is the storyboard's reserved area."""

    font_family: NonEmptyText = "Inter"
    font_weight: Literal[600, 700] = 700
    font_px: PositiveInteger = 64
    text_color: HexColor = "#F8FAFC"
    active_word_color: HexColor = "#22D3EE"
    max_lines: Literal[1, 2] = 2
    area: Rect = ChannelStyle().caption_reserved_area

    @model_validator(mode="after")
    def validate_area(self) -> Self:
        if self.area != ChannelStyle().caption_reserved_area:
            raise ValueError("captions must use the storyboard caption safe area")
        if self.font_px * self.max_lines * 1.25 > self.area.height:
            raise ValueError("caption lines must fit the caption area height")
        return self


class CaptionGrouping(ContractModel):
    min_words: Annotated[int, Field(ge=1, le=12, strict=True)] = 3
    max_words: Annotated[int, Field(ge=1, le=12, strict=True)] = 6
    max_line_chars: Annotated[int, Field(ge=8, le=40, strict=True)] = 24
    min_display_seconds: Annotated[float, Field(ge=0, le=2, strict=True)] = 0.6
    hold_seconds: Annotated[float, Field(ge=0, le=1, strict=True)] = 0.25
    low_confidence_threshold: Probability = 0.5

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.min_words > self.max_words:
            raise ValueError("min_words must not exceed max_words")
        return self


class RecognizerProvenance(ContractModel):
    provider: NonEmptyText
    model: NonEmptyText
    model_license: NonEmptyText | None = None
    package_version: NonEmptyText | None = None
    model_file: NonEmptyText | None = None
    model_sha256: Sha256 | None = None
    device: NonEmptyText | None = None
    language: Literal["en"] = "en"
    decoding: dict[str, str | float | bool | None] = {}
    is_fake: Annotated[bool, Field(strict=True)] = False


TimingSource = Literal["recognized", "partial_match", "interpolated"]


class CaptionWord(ContractModel):
    index: Annotated[int, Field(ge=0, strict=True)]
    text: NonEmptyText  # Verbatim approved script token, punctuation included.
    start_seconds: Seconds
    end_seconds: Seconds
    timing_source: TimingSource
    confidence: Probability | None
    recognized_text: str | None


class Caption(ContractModel):
    caption_id: Annotated[str, Field(pattern=r"^cap-\d{3}$")]
    sequence_order: PositiveInteger
    segment_id: UUID
    segment_order: PositiveInteger
    text: NonEmptyText
    lines: tuple[NonEmptyText, ...] = Field(min_length=1, max_length=2)
    start_seconds: Seconds
    end_seconds: Seconds
    start_frame: Frame
    end_frame: Frame
    timing_source: Literal["recognized", "mixed", "estimated"]
    words: tuple[CaptionWord, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_words(self) -> Self:
        if self.end_seconds <= self.start_seconds or self.end_frame <= self.start_frame:
            raise ValueError("captions need positive duration")
        if " ".join(word.text for word in self.words) != self.text or " ".join(self.lines) != self.text:
            raise ValueError("caption text must be its words verbatim")
        previous = self.start_seconds
        for word in self.words:
            if word.start_seconds < previous - TOLERANCE or word.end_seconds < word.start_seconds:
                raise ValueError("word timings must be ordered")
            previous = word.end_seconds
        if previous > self.end_seconds + TOLERANCE:
            raise ValueError("words must end within their caption")
        return self


WarningKind = Literal[
    "recognition_mismatch", "extra_recognized_words", "low_confidence",
    "interpolated_timing", "segment_not_recognized", "timing_adjusted",
]


class AlignmentWarning(ContractModel):
    kind: WarningKind
    segment_id: UUID
    script_text: str | None = None
    recognized_text: str | None = None
    detail: NonEmptyText


class SegmentAlignment(ContractModel):
    segment_id: UUID
    segment_order: PositiveInteger
    offset_seconds: Seconds
    duration_seconds: Seconds
    audio_file: NonEmptyText
    audio_sha256: Sha256
    script_word_count: PositiveInteger
    recognized_word_count: Annotated[int, Field(ge=0, strict=True)]
    recognized_words: Annotated[int, Field(ge=0, strict=True)]
    partial_words: Annotated[int, Field(ge=0, strict=True)]
    interpolated_words: Annotated[int, Field(ge=0, strict=True)]
    mean_confidence: Probability | None
    status: Literal["aligned", "partially_estimated", "estimated"]


SYNC_NOTE = (
    "Word times come from local speech recognition (Whisper word timestamps) on each "
    "measured narration segment, offset by that segment's measured start. Script words "
    "the recognizer did not match are interpolated and labeled; captions always show "
    "the approved script text, never the recognized text."
)


class CaptionTrack(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    fingerprint: Annotated[str, Field(pattern=r"^[0-9a-f]{16}$")]
    generated_at: AwareDatetime
    project_id: UUID
    workflow_id: UUID
    script_id: UUID
    script_revision: PositiveInteger
    script_sha256: Sha256
    narration_fingerprint: Annotated[str, Field(pattern=r"^[0-9a-f]{16}$")]
    narration_sha256: Sha256
    narration_duration_seconds: Seconds
    fps: Literal[30] = 30
    total_frames: PositiveInteger
    recognizer: RecognizerProvenance
    grouping: CaptionGrouping
    style: CaptionStyle
    segments: tuple[SegmentAlignment, ...] = Field(min_length=1)
    captions: tuple[Caption, ...] = Field(min_length=1)
    warnings: tuple[AlignmentWarning, ...] = ()
    sync_status: Literal["word_level_recognized", "partially_estimated", "estimated"]
    sync_note: Literal[SYNC_NOTE] = SYNC_NOTE
    srt_file: Literal["captions.srt"] = "captions.srt"
    srt_sha256: Sha256
    review_status: Literal["unreviewed"] = "unreviewed"
    publication_status: Literal["not_authorized"] = "not_authorized"

    @model_validator(mode="after")
    def validate_timeline(self) -> Self:
        previous_end, previous_frame, index = 0.0, 0, 0
        for number, caption in enumerate(self.captions, start=1):
            if caption.sequence_order != number or caption.caption_id != f"cap-{number:03d}":
                raise ValueError("captions must be identified and ordered consecutively")
            if caption.start_seconds < previous_end - TOLERANCE or caption.start_frame < previous_frame:
                raise ValueError("captions must not overlap")
            for word in caption.words:
                if word.index != index:
                    raise ValueError("caption words must cover the script once, in order")
                index += 1
            previous_end, previous_frame = caption.end_seconds, caption.end_frame
        if previous_end > self.narration_duration_seconds + TOLERANCE or previous_frame > self.total_frames:
            raise ValueError("captions must stay within the measured narration")
        if index != sum(segment.script_word_count for segment in self.segments):
            raise ValueError("every script word must appear in exactly one caption")
        return self
