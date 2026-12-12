"""Production input preparation and reporting; execution stays in ContentWorkflow."""

from decimal import Decimal
from pathlib import Path
import shlex
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import ConfigDict, Field, ValidationError, model_validator

from studioflow_ai.agents.research import ContentCategory
from studioflow_ai.models import ContractModel, Source
from studioflow_ai.providers import OpenAISettings, SpendingLedger
from studioflow_ai.storage import SavedWorkflowRun, run_summary
from studioflow_ai.workflows import WorkflowRequest


PILOT_TOPIC = "How does a 3D printer know where to move?"
DEFAULT_AUDIENCE = "Curious viewers without specialist knowledge"


class SourceInputError(ValueError):
    def __init__(self) -> None:
        super().__init__("Source input is unreadable, invalid, or missing explicit provenance or evidence.")


class SourceInput(ContractModel):
    """Every excerpt is declared a quotation; paraphrases belong in Source.notes."""

    model_config = ConfigDict(hide_input_in_errors=True)

    input_is_synthetic: Annotated[bool, Field(strict=True)]
    excerpt_kind: Literal["verbatim_quotations"]
    sources: tuple[Source, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_evidence(self) -> Self:
        ids = [source.id for source in self.sources]
        if len(ids) != len(set(ids)) or any(not source.excerpts for source in self.sources):
            raise ValueError("source IDs must be unique and each source needs quoted evidence")
        return self


def load_source_input(path: Path) -> SourceInput:
    bundle = None
    try:
        bundle = SourceInput.model_validate_json(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValidationError):
        pass
    if bundle is None:
        raise SourceInputError()
    return bundle


def prepare_request(
    bundle: SourceInput, *, topic: str = PILOT_TOPIC, category: ContentCategory = "engineering",
    audience: str = DEFAULT_AUDIENCE, duration: float = 75.0,
    editorial_angle: str | None = None, project_id: UUID | None = None,
) -> WorkflowRequest:
    if editorial_angle is not None and not editorial_angle.strip():
        raise ValueError("Editorial angle must not be blank.")
    # 75 seconds -> 170–185 words at 150 WPM; reserve space for pauses.
    # Let WorkflowRequest reject non-finite/out-of-range durations before arithmetic.
    request = WorkflowRequest(
        project_id=project_id or uuid4(), topic=topic, content_category=category,
        target_audience=audience, target_duration_seconds=duration,
        sources=bundle.sources, input_is_synthetic=bundle.input_is_synthetic,
    )
    minimum = round((request.target_duration_seconds - 7) * 150 / 60)
    maximum = int((request.target_duration_seconds - 1) * 150 / 60)
    angle = (
        "Create an original, engaging animated educational TikTok explainer. "
        "Open with a compelling question; introduce technical vocabulary naturally; "
        "use an intuitive concrete example; avoid exaggerated claims; "
        f"target approximately {minimum}–{maximum} narration words at a 150 WPM planning pace, "
        "allowing for pauses. End with a memorable educational takeaway. "
        "Use only facts supported by the supplied research; do not force predetermined narration."
    )
    focus = ()
    if request.topic == PILOT_TOPIC:
        angle += (
            " Scope: common filament-based FDM/FFF 3D printers. Explain slicing, G-code, "
            "coordinate-based movements, firmware, and motor control. Consider tracing a "
            "square or drawing a route as an analogy. Do not claim that all printers use "
            "identical commands, firmware, or kinematics. Preserve hardware-specific qualifications."
        )
        focus = (
            "Scope the explanation to common filament-based FDM/FFF printers.",
            "Explain the path from a model through slicing and G-code coordinates to firmware and stepper motion.",
            "Distinguish feed rate, acceleration, coordinate modes, and machine-specific kinematics where supported.",
            "Do not invent homing-sensor details or universal firmware behavior absent from the supplied evidence.",
        )
    if editorial_angle is not None:
        angle += f" Additional editorial preference: {editorial_angle.strip()}"
    return WorkflowRequest.model_validate({
        **request.model_dump(), "editorial_angle": angle, "research_focus": focus,
        "tone": "Engaging, approachable, and technically credible", "words_per_minute": 150.0,
    })


def describe_plan(request: WorkflowRequest, settings: OpenAISettings, *, workspace: Path,
                  spending_ledger: Path, source_file: Path) -> dict:
    from studioflow_ai.providers import BudgetLimits
    return {
        "mode": "dry_run", "network_requests": 0, "credentials_read": False,
        "storage_writes": False, "project_id": str(request.project_id), "topic": request.topic,
        "platform": "tiktok", "content_category": request.content_category,
        "target_audience": request.target_audience,
        "target_duration_seconds": request.target_duration_seconds,
        "input_is_synthetic": request.input_is_synthetic, "source_file": str(source_file),
        "available_sources": [{"id": str(source.id), "title": source.title, "url": str(source.url),
                               "publisher": source.publisher, "retrieval_date": source.retrieval_date.isoformat(),
                               "evidence_excerpt_count": len(source.excerpts)} for source in request.sources],
        "provider": "openai", "model": settings.model,
        "budget": BudgetLimits().model_dump(mode="json"), "automatic_retries": 0,
        "planned_stages": [{"stage": stage, "max_output_tokens": settings.max_output_tokens}
                           for stage in ("research", "scriptwriting", "fact_checking")],
        "editorial_angle": request.editorial_angle, "words_per_minute": request.words_per_minute,
        "workspace": str(workspace), "spending_ledger": str(spending_ledger),
        "cost_notice": "Downstream prompts depend on earlier outputs; their exact sizes/costs cannot be calculated in advance. Each actual request is estimated and reserved by the existing provider/ledger before execution.",
        "notice": ("SYNTHETIC INPUT — UNSUITABLE FOR PUBLICATION; live production is blocked."
                   if request.input_is_synthetic else "Prepared real source input; no research, narration, or factual review has been generated or approved."),
        "human_approval": "not_approved", "publication_status": "not_authorized",
    }


def production_summary(run: SavedWorkflowRun, ledger: SpendingLedger, *, workspace: Path,
                       export_directory: Path | None) -> dict:
    result = run.result
    rows = [row for row in ledger.records()
            if run.spending is not None and row.workflow_id == run.spending.budget_workflow_id]
    unknown = sum(not row.usage_known for row in rows)
    known_costs = [row.usage_cost_usd for row in rows if row.usage_cost_usd is not None]
    blockers = None
    if result.factchecking is not None:
        report = result.factchecking.report
        blockers = [finding.model_dump(mode="json") for finding in report.research_report.findings
                    if finding.status != "supported"]
        blockers += [{"segment_id": str(review.segment_id), **finding.model_dump(mode="json")}
                     for review in report.segment_reviews for finding in review.findings
                     if finding.status != "supported"]
    script = result.scriptwriting
    return {
        "mode": "live", **run_summary(run),
        "stages": [stage.model_dump(mode="json", include={
            "stage", "status", "provider", "model", "request_id", "usage", "failure",
        }) for stage in result.stages],
        "research_claim_count": len(result.research.brief.claims) if result.research else None,
        "narration_word_count": script.narration_word_count if script else None,
        "estimated_narration_duration_seconds": script.estimated_narration_duration_seconds if script else None,
        "blocking_findings": blockers,
        "review_complete": result.factchecking.review_complete if result.factchecking else None,
        "local_spending": {
            "accounted_usd": str(sum((row.accounted_usd for row in rows), Decimal(0))),
            "known_usage_cost_usd": str(sum(known_costs, Decimal(0))) if known_costs else None,
            "unknown_usage_reservations": unknown, "reservation_count": len(rows),
            "notice": "Accounted exposure includes unresolved reservations; known usage cost is not a vendor invoice.",
        },
        "workspace": str(workspace), "saved": True,
        "export_directory": str(export_directory) if export_directory else None,
        "narration_path": str(export_directory / "script.json") if export_directory and script else None,
        "inspect_command": shlex.join([".venv/bin/python", "-m", "scripts.workspace", "--database",
                                       str(workspace), "run", str(result.workflow_id), "--full"]),
    }
