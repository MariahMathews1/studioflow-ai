"""Dry-run by default; one billable call requires --provider openai --live."""

import argparse
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, ConfigDict

from studioflow_ai.providers import (
    BudgetLimits, GenerationRequest, OpenAIProvider, OpenAISettings, ProviderError,
    SpendingLedger, parse_structured_response,
)


class SmokeOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    message: str


def smoke_request() -> GenerationRequest:
    return GenerationRequest(
        task="openai-structured-smoke",
        system_instructions="Return a JSON object with message set to 'StudioFlow connection OK'.",
        user_prompt="This is a bounded connectivity test, not research. Return the requested object.",
        max_output_tokens=128, output_schema=SmokeOutput.model_json_schema(),
    )


def main(argv: list[str] | None = None, *, client=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("mock", "openai"), default="mock")
    parser.add_argument("--live", action="store_true", help="Authorize one billable API request")
    parser.add_argument("--model", default="gpt-6.1-terra")
    parser.add_argument("--ledger", type=Path, default=Path("data/spending.sqlite3"))
    args = parser.parse_args(argv)
    if args.live and args.provider != "openai":
        parser.error("--live also requires explicit --provider openai")
    workflow_id = uuid4()
    try:
        settings = OpenAISettings(model=args.model, max_output_tokens=128)
        provider = OpenAIProvider(budget_workflow_id=workflow_id, settings=settings)
        request = smoke_request()
        estimate = provider.estimate(request)
        if not args.live:
            print(json.dumps({
                "mode": "dry_run", "network_requests": 0, "credentials_read": False,
                "notice": "No API call or spending reservation. Live execution requires --provider openai --live.",
                "estimate": estimate.model_dump(mode="json"),
                "default_limits": BudgetLimits().model_dump(mode="json"),
            }, indent=2))
            return 0
        # Only nonsecret budget settings are read here. No dotenv loader is used.
        limits = BudgetLimits(
            monthly_usd=Decimal(os.environ.get("STUDIOFLOW_LLM_MONTHLY_BUDGET_USD", "5.00")),
            workflow_usd=Decimal(os.environ.get("STUDIOFLOW_WORKFLOW_ALLOWANCE_USD", "0.50")),
            max_calls_per_workflow=int(os.environ.get("STUDIOFLOW_MAX_CALLS_PER_WORKFLOW", "3")),
        )
        ledger = SpendingLedger(args.ledger, limits=limits)
        provider = OpenAIProvider(
            ledger=ledger, budget_workflow_id=workflow_id, settings=settings,
            allow_live=True, client=client,
        )
        response = provider.generate(request)
        result = parse_structured_response(response, SmokeOutput)
        if result.message != "StudioFlow connection OK":
            # Structural validation alone does not validate the expected test value.
            from studioflow_ai.providers import InvalidResponseError
            raise InvalidResponseError()
        record = next(row for row in ledger.records() if row.workflow_id == workflow_id)
        print(json.dumps({
            "mode": "live", "output": result.model_dump(),
            "response": {key: value for key, value in response.model_dump(mode="json").items()
                         if key != "content"},
            "estimate": estimate.model_dump(mode="json"),
            "spending": record.model_dump(mode="json"),
            "notice": "Local cost accounting is not a vendor billing limit or invoice.",
        }, indent=2))
        return 0
    except ProviderError as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc),
                          "retryable": exc.retryable, "automatic_retries": 0}))
        return 1
    except (ValueError, InvalidOperation):
        # Validation exceptions and environment values must not be printed.
        print(json.dumps({"error": "ConfigurationError", "message": "Invalid smoke-test settings."}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
