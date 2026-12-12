"""Evidence-limited review with deterministic coverage and editorial outcomes."""

import json
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import ConfigDict, Field, ValidationError, model_validator

from studioflow_ai.models import (
    ContractModel, FactCheckStatus, NonEmptyText, PositiveInteger,
    ScriptFactCheckReport, VideoProject,
)
from studioflow_ai.providers import (
    AIProvider, GenerationRequest, InvalidResponseError, TokenUsage,
    ValidationIssue, parse_structured_response,
)

from .prompts import FACT_CHECKING_SYSTEM_INSTRUCTIONS
from .research import ResearchResult
from .scriptwriting import ScriptwritingRequest, ScriptwritingResult


ReviewOutcome = Literal["ready_for_human_review", "revision_required", "incomplete_review"]


class FactCheckingInputError(ValueError):
    def __init__(self) -> None:
        super().__init__("Fact-checking input is invalid or lacks compatible source evidence.")


class FactCheckingRequest(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    project_id: UUID
    research: ResearchResult
    scriptwriting: ScriptwritingResult
    script_id: UUID
    script_revision: PositiveInteger

    @model_validator(mode="after")
    def validate_artifacts(self) -> Self:
        script = self.scriptwriting.script
        if self.research != self.scriptwriting.research:
            raise ValueError("supplied research must exactly match the scriptwriting handoff")
        if script.id != self.script_id or script.revision != self.script_revision:
            raise ValueError("requested script identity and revision must match the artifact")
        # Reuse the existing input evidence rules and project relationship checks.
        ScriptwritingRequest(
            project_id=self.project_id, topic=script.title, research=self.research,
        )
        VideoProject(
            id=self.project_id, topic=script.title,
            research_briefs=(self.research.brief,), scripts=(script,),
        )
        if not any(segment.claim_ids for segment in script.segments):
            raise ValueError("a script requires research claim references")
        return self


def _assess_report(
    request: FactCheckingRequest, report: ScriptFactCheckReport
) -> tuple[tuple[UUID, ...], tuple[UUID, ...], bool]:
    """Reject invalid references; return uncovered claims/segments and blockers."""
    script = request.scriptwriting.script
    brief = request.research.brief
    compatible = True
    try:
        VideoProject(
            id=request.project_id, topic=script.title,
            research_briefs=(brief,), scripts=(script,),
            fact_check_reports=(report.research_report,),
        )
    except ValidationError:
        compatible = False
    if not compatible:
        raise ValueError("research report relationships or declared claim coverage are invalid")

    sources = {source.id: source for source in brief.sources}
    claims = {claim.id for claim in brief.claims}
    segments = {segment.id: segment for segment in script.segments}
    narrated_claims = {claim_id for segment in script.segments for claim_id in segment.claim_ids}
    reviewed_claims = {finding.claim_id for finding in report.research_report.findings}
    blockers = any(
        finding.status != FactCheckStatus.SUPPORTED
        for finding in report.research_report.findings
    )
    for finding in report.research_report.findings:
        if any(not sources[source_id].excerpts for source_id in finding.source_ids):
            raise ValueError("research findings must cite supplied excerpts")

    completed_segments = set()
    for review in report.segment_reviews:
        if review.segment_id not in segments:
            raise ValueError("segment review references an unknown segment")
        segment = segments[review.segment_id]
        reviewed_segment_claims = set()
        for finding in review.findings:
            if (not set(finding.claim_ids) <= claims
                    or not set(finding.source_ids) <= sources.keys()):
                raise ValueError("narration finding references unknown claims or sources")
            if any(not sources[source_id].excerpts for source_id in finding.source_ids):
                raise ValueError("narration findings must cite supplied excerpts")
            if finding.assertion not in segment.narration_text:
                raise ValueError("narration assertion must quote the reviewed segment")
            reviewed_segment_claims.update(finding.claim_ids)
            blockers |= finding.status != FactCheckStatus.SUPPORTED
        if review.status == "no_factual_assertions":
            if segment.claim_ids:
                raise ValueError("a cited segment cannot bypass factual review")
            completed_segments.add(segment.id)
        elif review.status == "reviewed":
            if not set(segment.claim_ids) <= reviewed_segment_claims:
                raise ValueError("reviewed segments must address their cited claims")
            completed_segments.add(segment.id)

    return (
        tuple(sorted(narrated_claims - reviewed_claims, key=str)),
        tuple(segment.id for segment in script.segments if segment.id not in completed_segments),
        blockers,
    )


def _outcome(complete: bool, blockers: bool) -> ReviewOutcome:
    # Preserve unfavorable findings even when the rest of the review is incomplete.
    if blockers:
        return "revision_required"
    return "ready_for_human_review" if complete else "incomplete_review"


class FactCheckingResult(ContractModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    request: FactCheckingRequest
    report: ScriptFactCheckReport
    provider: NonEmptyText
    model: NonEmptyText
    request_id: NonEmptyText | None
    usage: TokenUsage | None
    provider_is_simulated: Annotated[bool, Field(strict=True)]
    is_simulated: Annotated[bool, Field(strict=True)]
    input_is_synthetic: Annotated[bool, Field(strict=True)]
    review_complete: Annotated[bool, Field(strict=True)]
    missing_claim_ids: tuple[UUID, ...]
    unreviewed_segment_ids: tuple[UUID, ...]
    has_blocking_findings: Annotated[bool, Field(strict=True)]
    outcome: ReviewOutcome
    human_approval: Literal["not_approved"] = "not_approved"
    publication_status: Literal["not_authorized"] = "not_authorized"
    limitations: tuple[NonEmptyText, ...] = (
        "Supplied evidence only; no independent verification.",
        "AI review can miss or misclassify factual assertions.",
        "Human editorial review and approval are required.",
    )

    @model_validator(mode="after")
    def validate_derived_state(self) -> Self:
        missing, unreviewed, blockers = _assess_report(self.request, self.report)
        complete = not missing and not unreviewed
        if (self.missing_claim_ids, self.unreviewed_segment_ids, self.has_blocking_findings) != (
            missing, unreviewed, blockers,
        ) or self.review_complete != complete or self.outcome != _outcome(complete, blockers):
            raise ValueError("review coverage and outcome must match all findings")
        if self.is_simulated != (
            self.provider_is_simulated or self.request.scriptwriting.is_simulated
            or self.request.research.is_simulated
        ) or self.input_is_synthetic != self.request.research.input_is_synthetic:
            raise ValueError("review must preserve upstream simulation and synthetic provenance")
        if self.usage is not None and self.usage.is_simulated != self.provider_is_simulated:
            raise ValueError("review usage must describe the current provider")
        return self


class FactCheckingAgent:
    def __init__(self, provider: AIProvider) -> None:
        self._provider = provider

    def run(self, request: FactCheckingRequest) -> FactCheckingResult:
        validated = None
        if isinstance(request, FactCheckingRequest):
            try:
                validated = FactCheckingRequest.model_validate(request.model_dump(warnings=False))
            except ValidationError:
                pass
        if validated is None:
            raise FactCheckingInputError()
        request = validated
        response = self._provider.generate(GenerationRequest(
            task="fact_checking", system_instructions=FACT_CHECKING_SYSTEM_INSTRUCTIONS,
            user_prompt=request.model_dump_json(),
            output_schema=ScriptFactCheckReport.model_json_schema(),
        ))
        report = parse_structured_response(response, ScriptFactCheckReport)
        assessment = None
        try:
            assessment = _assess_report(request, report)
        except ValueError:
            pass
        if assessment is None:
            raise InvalidResponseError(issues=(ValidationIssue(("report",), "invalid_review"),))
        missing, unreviewed, blockers = assessment
        complete = not missing and not unreviewed
        simulated = response.is_simulated or request.scriptwriting.is_simulated
        synthetic = request.research.input_is_synthetic
        label = "SIMULATED REVIEW" if simulated else "AUTOMATED REVIEW"
        if synthetic:
            label += " / SYNTHETIC INPUT"
        if simulated or synthetic:
            label += " — UNSUITABLE FOR PUBLICATION"
        report = ScriptFactCheckReport.model_validate({
            **report.model_dump(),
            "review_notice": label + "; NOT HUMAN APPROVAL OR PUBLICATION AUTHORIZATION.",
        })
        return FactCheckingResult(
            request=request, report=report, provider=response.provider, model=response.model,
            request_id=response.request_id, usage=response.usage,
            provider_is_simulated=response.is_simulated, is_simulated=simulated,
            input_is_synthetic=synthetic, review_complete=complete,
            missing_claim_ids=missing, unreviewed_segment_ids=unreviewed,
            has_blocking_findings=blockers, outcome=_outcome(complete, blockers),
        )
