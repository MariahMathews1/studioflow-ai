"""Typed, JSON-serializable research and script contracts; no workflow execution."""

from __future__ import annotations

from collections.abc import Hashable, Iterable
from datetime import date
from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    model_validator,
)


NonEmptyText = Annotated[str, Field(min_length=1)]
PositiveInteger = Annotated[int, Field(gt=0, strict=True)]
Seconds = Annotated[float, Field(gt=0, strict=True)]


def _require_unique(values: Iterable[Hashable], label: str) -> None:
    items = tuple(values)
    if len(items) != len(set(items)):
        raise ValueError(f"{label} must be unique")


def _require_references(
    references: Iterable[UUID], available: set[UUID], label: str
) -> None:
    missing = set(references) - available
    if missing:
        raise ValueError(f"{label} reference unknown IDs: {sorted(map(str, missing))}")


class ContractModel(BaseModel):
    """Immutable snapshots that reject misspelled or unexpected input fields."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
        allow_inf_nan=False,
        validate_default=True,
    )

    schema_version: Literal["1.0"] = "1.0"


class Source(ContractModel):
    id: UUID = Field(default_factory=uuid4)
    title: NonEmptyText
    url: HttpUrl
    publisher: NonEmptyText
    publication_date: date | None = None
    retrieval_date: date
    excerpts: tuple[NonEmptyText, ...] = ()
    notes: NonEmptyText | None = None

    @model_validator(mode="after")
    def validate_provenance(self) -> Self:
        if not self.excerpts and self.notes is None:
            raise ValueError("source requires supporting excerpts or notes")
        if self.publication_date and self.publication_date > self.retrieval_date:
            raise ValueError("publication_date must not follow retrieval_date")
        return self


class ResearchClaim(ContractModel):
    id: UUID = Field(default_factory=uuid4)
    statement: NonEmptyText
    source_ids: tuple[UUID, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_sources(self) -> Self:
        _require_unique(self.source_ids, "claim source IDs")
        return self


class ResearchBrief(ContractModel):
    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    summary: NonEmptyText
    sources: tuple[Source, ...] = Field(min_length=1)
    claims: tuple[ResearchClaim, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        _require_unique((source.id for source in self.sources), "source IDs")
        _require_unique((claim.id for claim in self.claims), "research claim IDs")
        source_ids = {source.id for source in self.sources}
        for claim in self.claims:
            _require_references(claim.source_ids, source_ids, "claim sources")
        return self


class ScriptSegment(ContractModel):
    id: UUID = Field(default_factory=uuid4)
    sequence_order: PositiveInteger
    narration_text: NonEmptyText
    estimated_duration_seconds: Seconds
    claim_ids: tuple[UUID, ...] = ()

    @model_validator(mode="after")
    def validate_claims(self) -> Self:
        _require_unique(self.claim_ids, "segment claim IDs")
        return self


class VideoScript(ContractModel):
    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    revision: PositiveInteger
    research_brief_id: UUID
    title: NonEmptyText
    target_duration_seconds: Annotated[float, Field(ge=65, le=90, strict=True)] = 75.0
    segments: tuple[ScriptSegment, ...] = Field(min_length=1)

    @property
    def estimated_speech_duration_seconds(self) -> float:
        """Sum draft estimates; this is never a measured audio duration."""
        return sum(segment.estimated_duration_seconds for segment in self.segments)

    @model_validator(mode="after")
    def validate_segments(self) -> Self:
        _require_unique((segment.id for segment in self.segments), "segment IDs")
        orders = [segment.sequence_order for segment in self.segments]
        if orders != list(range(1, len(self.segments) + 1)):
            raise ValueError("segments must be ordered consecutively starting at 1")
        return self


class FactCheckStatus(StrEnum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNCERTAIN = "uncertain"
    CONTRADICTED = "contradicted"


class FactCheckReportStatus(StrEnum):
    NOT_REVIEWED = "not_reviewed"
    INCOMPLETE = "incomplete"
    NEEDS_REVISION = "needs_revision"
    SUPPORTED = "supported"


class FactCheckFinding(ContractModel):
    id: UUID = Field(default_factory=uuid4)
    claim_id: UUID
    status: FactCheckStatus
    rationale: NonEmptyText
    source_ids: tuple[UUID, ...] = ()
    recommended_correction: NonEmptyText | None = None

    @model_validator(mode="after")
    def validate_evidence(self) -> Self:
        _require_unique(self.source_ids, "finding source IDs")
        if self.status in {FactCheckStatus.SUPPORTED, FactCheckStatus.CONTRADICTED}:
            if not self.source_ids:
                raise ValueError("supported or contradicted findings require source IDs")
        return self


class FactCheckReport(ContractModel):
    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    script_id: UUID
    script_revision: PositiveInteger
    status: FactCheckReportStatus = FactCheckReportStatus.NOT_REVIEWED
    findings: tuple[FactCheckFinding, ...] = ()

    @model_validator(mode="after")
    def validate_status(self) -> Self:
        _require_unique((finding.id for finding in self.findings), "finding IDs")
        _require_unique((finding.claim_id for finding in self.findings), "reviewed claims")
        if self.status == FactCheckReportStatus.NOT_REVIEWED:
            if self.findings:
                raise ValueError("not_reviewed reports cannot contain findings")
        elif not self.findings:
            raise ValueError("a reviewed report requires findings")

        has_blockers = any(
            finding.status != FactCheckStatus.SUPPORTED for finding in self.findings
        )
        if self.status == FactCheckReportStatus.SUPPORTED and has_blockers:
            raise ValueError("supported reports require every finding to be supported")
        if self.status == FactCheckReportStatus.NEEDS_REVISION and not has_blockers:
            raise ValueError("needs_revision reports require an unresolved finding")
        return self


class NarrationFinding(ContractModel):
    """An assertion in narration, including an assertion with no research citation."""

    id: UUID = Field(default_factory=uuid4)
    assertion: NonEmptyText
    status: FactCheckStatus
    rationale: NonEmptyText
    claim_ids: tuple[UUID, ...] = ()
    source_ids: tuple[UUID, ...] = ()
    recommended_correction: NonEmptyText | None = None

    @model_validator(mode="after")
    def validate_evidence(self) -> Self:
        _require_unique(self.claim_ids, "narration claim IDs")
        _require_unique(self.source_ids, "narration source IDs")
        if self.status in {FactCheckStatus.SUPPORTED, FactCheckStatus.CONTRADICTED}:
            if not self.source_ids:
                raise ValueError("supported or contradicted findings require source IDs")
        return self


class NarrationSegmentReview(ContractModel):
    segment_id: UUID
    status: Literal["reviewed", "no_factual_assertions", "not_reviewed"]
    rationale: NonEmptyText
    findings: tuple[NarrationFinding, ...] = ()

    @model_validator(mode="after")
    def validate_review(self) -> Self:
        if self.status == "reviewed" and not self.findings:
            raise ValueError("reviewed factual segments require findings")
        if self.status == "no_factual_assertions" and self.findings:
            raise ValueError("nonfactual segments cannot contain factual findings")
        # An unfinished segment can retain findings already discovered.
        return self


class ScriptFactCheckReport(ContractModel):
    """Compose the legacy research-claim report with a narration review layer."""

    research_report: FactCheckReport
    segment_reviews: tuple[NarrationSegmentReview, ...] = ()
    scope: Literal["supplied_evidence_only"] = "supplied_evidence_only"
    review_notice: NonEmptyText | None = None

    @model_validator(mode="after")
    def validate_uniqueness(self) -> Self:
        _require_unique((review.segment_id for review in self.segment_reviews), "reviewed segments")
        ids = [finding.id for finding in self.research_report.findings]
        ids.extend(finding.id for review in self.segment_reviews for finding in review.findings)
        _require_unique(ids, "review finding IDs")
        return self


class ScriptApproval(ContractModel):
    """A recorded human assertion, not an authorization or approval workflow."""

    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    script_id: UUID
    script_revision: PositiveInteger
    approved_by: NonEmptyText
    approved_at: AwareDatetime
    notes: NonEmptyText | None = None


class VideoProject(ContractModel):
    """An in-memory aggregate that validates relationships between handoffs."""

    id: UUID = Field(default_factory=uuid4)
    topic: NonEmptyText
    description: NonEmptyText | None = None
    platform: Literal["tiktok"] = "tiktok"
    research_briefs: tuple[ResearchBrief, ...] = ()
    scripts: tuple[VideoScript, ...] = ()
    fact_check_reports: tuple[FactCheckReport, ...] = ()
    script_approvals: tuple[ScriptApproval, ...] = ()

    @model_validator(mode="after")
    def validate_relationships(self) -> Self:
        _require_unique((brief.id for brief in self.research_briefs), "research brief IDs")
        _require_unique(
            ((script.id, script.revision) for script in self.scripts), "script revisions"
        )
        _require_unique((report.id for report in self.fact_check_reports), "report IDs")
        _require_unique((approval.id for approval in self.script_approvals), "approval IDs")

        for artifact in (
            *self.research_briefs,
            *self.scripts,
            *self.fact_check_reports,
            *self.script_approvals,
        ):
            if artifact.project_id != self.id:
                raise ValueError("every artifact project_id must match the project ID")

        briefs = {brief.id: brief for brief in self.research_briefs}
        scripts = {(script.id, script.revision): script for script in self.scripts}
        for script in self.scripts:
            if script.research_brief_id not in briefs:
                raise ValueError("script references an unknown research brief")
            claim_ids = {claim.id for claim in briefs[script.research_brief_id].claims}
            for segment in script.segments:
                _require_references(segment.claim_ids, claim_ids, "segment claims")

        for report in self.fact_check_reports:
            key = (report.script_id, report.script_revision)
            if key not in scripts:
                raise ValueError("report references an unknown script revision")
            script = scripts[key]
            brief = briefs[script.research_brief_id]
            narrated_claims = {claim for segment in script.segments for claim in segment.claim_ids}
            source_ids = {source.id for source in brief.sources}
            reviewed_claims = {finding.claim_id for finding in report.findings}
            _require_references(reviewed_claims, narrated_claims, "finding claims")
            for finding in report.findings:
                _require_references(finding.source_ids, source_ids, "finding sources")

            complete = reviewed_claims == narrated_claims
            if report.status in {
                FactCheckReportStatus.SUPPORTED,
                FactCheckReportStatus.NEEDS_REVISION,
            } and not complete:
                raise ValueError("completed reports must cover every narrated claim")
            if report.status == FactCheckReportStatus.INCOMPLETE and complete:
                raise ValueError("incomplete reports must leave narrated claims unreviewed")

        for approval in self.script_approvals:
            if (approval.script_id, approval.script_revision) not in scripts:
                raise ValueError("approval references an unknown script revision")
        return self
