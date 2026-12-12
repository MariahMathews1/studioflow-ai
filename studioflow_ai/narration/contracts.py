"""Narration settings, approval records, and the narration.json manifest."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, ConfigDict, Field, model_validator

from studioflow_ai.models import ContractModel, NonEmptyText, PositiveInteger, ScriptApproval


TARGET_MIN_SECONDS = 65.0
TARGET_MAX_SECONDS = 90.0
AI_NARRATION_NOTICE = (
    "AI-generated synthetic narration (local text-to-speech). Requires AI disclosure "
    "review before any publication. Not authorized for publication."
)

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Duration = Annotated[float, Field(ge=0, strict=True)]
Speed = Annotated[float, Field(ge=0.5, le=2.0, strict=True)]
Pause = Annotated[float, Field(ge=0, le=2.0, strict=True)]
Voice = Annotated[str, Field(pattern=r"^[a-z]{2}_[a-z0-9]+$")]


class NarrationSettings(ContractModel):
    voice: Voice = "af_heart"
    speed: Speed = 1.0
    # Silence inserted between segments; never a change to approved text.
    pause_seconds: Pause = 0.25


class ApprovalRecord(ContractModel):
    """Owner approval of one exact saved script snapshot for narration only."""

    model_config = ConfigDict(hide_input_in_errors=True)

    approval: ScriptApproval
    workflow_id: UUID
    script_sha256: Sha256
    scope: Literal["narration_development_only"] = "narration_development_only"
    publication_status: Literal["not_authorized"] = "not_authorized"


class ModelProvenance(ContractModel):
    provider: NonEmptyText
    model: NonEmptyText
    model_license: NonEmptyText | None = None
    package_version: NonEmptyText | None = None
    model_file: NonEmptyText | None = None
    model_revision: NonEmptyText | None = None
    model_sha256: Sha256 | None = None
    device: NonEmptyText | None = None
    lang_code: NonEmptyText | None = None
    sample_rate: PositiveInteger
    is_fake: Annotated[bool, Field(strict=True)] = False


class SegmentAudio(ContractModel):
    segment_id: UUID
    sequence_order: PositiveInteger
    narration_text: NonEmptyText
    word_count: PositiveInteger
    phonemes: str | None = None
    estimated_duration_seconds: Duration
    file: NonEmptyText
    sha256: Sha256
    measured_duration_seconds: Duration
    start_seconds: Duration
    end_seconds: Duration


class TimingReport(ContractModel):
    measured_duration_seconds: Duration
    estimated_duration_seconds: Duration
    script_target_seconds: Duration
    target_min_seconds: float = TARGET_MIN_SECONDS
    target_max_seconds: float = TARGET_MAX_SECONDS
    fits_target: Annotated[bool, Field(strict=True)]
    status: Literal["within_target", "too_short", "too_long"]
    note: NonEmptyText = "Measured with FFprobe. Narration is never truncated or rewritten to fit."


class NarrationManifest(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    fingerprint: Annotated[str, Field(pattern=r"^[0-9a-f]{16}$")]
    generated_at: AwareDatetime
    project_id: UUID
    workflow_id: UUID
    script_id: UUID
    script_revision: PositiveInteger
    script_sha256: Sha256
    script_title: NonEmptyText
    approval_id: UUID
    approved_by: NonEmptyText
    approved_at: AwareDatetime
    approval_scope: Literal["narration_development_only"] = "narration_development_only"
    settings: NarrationSettings
    model: ModelProvenance
    segments: tuple[SegmentAudio, ...] = Field(min_length=1)
    narration_file: Literal["narration.wav"] = "narration.wav"
    narration_sha256: Sha256
    channels: Literal[1] = 1
    timing: TimingReport
    ai_generated: Literal[True] = True
    synthetic_voice: Literal[True] = True
    disclosure_notice: Literal[AI_NARRATION_NOTICE] = AI_NARRATION_NOTICE
    disclosure_review: Literal["pending"] = "pending"
    human_audio_review: Literal["pending"] = "pending"
    publication_status: Literal["not_authorized"] = "not_authorized"
    workflow_is_simulated: Annotated[bool, Field(strict=True)] | None
    input_is_synthetic: Annotated[bool, Field(strict=True)]

    @model_validator(mode="after")
    def validate_segments(self) -> Self:
        orders = [segment.sequence_order for segment in self.segments]
        if orders != list(range(1, len(self.segments) + 1)):
            raise ValueError("narration segments must be ordered consecutively")
        previous_end = 0.0
        for segment in self.segments:
            if segment.start_seconds < previous_end - 1e-6 or segment.end_seconds < segment.start_seconds:
                raise ValueError("segment timings must be ordered and non-overlapping")
            previous_end = segment.end_seconds
        return self
