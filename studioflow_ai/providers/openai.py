"""Opt-in synchronous Responses API adapter. Importing never reads credentials."""

from decimal import Decimal
import json
import os
import re
from typing import Annotated, Literal
from uuid import UUID

import openai as sdk
from pydantic import Field, ValidationError

from .budget import ModelPricing, SpendingLedger, TERRA_PRICING
from .contracts import GenerationRequest, GenerationResponse, ProviderModel, TokenUsage
from .errors import (
    AuthenticationError, InsufficientQuotaError, InvalidResponseError,
    ProviderConfigurationError, ProviderConnectionError, ProviderError,
    ProviderServiceError, ProviderTimeoutError, RateLimitError, RequestRejectedError,
)
from .openai_schema import structured_output_schema


class OpenAIModelPolicy(ProviderModel):
    """An explicit capability record is required alongside custom model pricing."""

    model: str = "gpt-6.1-terra"
    reasoning_efforts: tuple[str, ...] = ("none", "low", "medium", "high", "xhigh", "max")
    temperature_efforts: tuple[str, ...] = ("none",)
    explicit_cache_control: Literal[True] = True


class OpenAISettings(ProviderModel):
    model: str = Field(default="gpt-6.1-terra", min_length=1)
    reasoning_effort: str = "none"
    max_output_tokens: Annotated[int, Field(gt=0, le=8192, strict=True)] = 4096
    # Well below Terra's >272k long-context surcharge threshold.
    max_estimated_input_tokens: Annotated[int, Field(gt=0, le=64000, strict=True)] = 64000
    timeout_seconds: Annotated[float, Field(gt=0, le=120)] = 60


class RequestEstimate(ProviderModel):
    model: str
    input_tokens: int
    max_output_tokens: int
    estimated_usd: Decimal


class OpenAIProvider:
    """One request, zero retries; a shared budget UUID binds a three-call run.

    Execution requires allow_live=True. Injected clients are an offline testing
    seam and must implement with_options(...).responses.create(...), like the SDK.
    No API key is read until a real client is needed by an explicitly live call.
    """

    def __init__(
        self, *, budget_workflow_id: UUID, ledger: SpendingLedger | None = None,
        settings: OpenAISettings | None = None, pricing: ModelPricing | None = None,
        policy: OpenAIModelPolicy | None = None, client=None, allow_live: bool = False,
    ) -> None:
        self.settings = OpenAISettings.model_validate((settings or OpenAISettings()).model_dump())
        self.pricing = ModelPricing.model_validate((pricing or TERRA_PRICING).model_dump())
        self.policy = OpenAIModelPolicy.model_validate((policy or OpenAIModelPolicy()).model_dump())
        if (self.settings.model != self.pricing.model or self.settings.model != self.policy.model
                or self.settings.reasoning_effort not in self.policy.reasoning_efforts
                or not isinstance(budget_workflow_id, UUID) or type(allow_live) is not bool):
            raise ProviderConfigurationError()
        self.ledger = ledger
        self.budget_workflow_id = budget_workflow_id
        self._client = client
        self._allow_live = allow_live

    def _parameters(self, request: GenerationRequest) -> dict:
        valid = None
        if isinstance(request, GenerationRequest):
            try:
                valid = GenerationRequest.model_validate(request.model_dump(warnings=False))
            except ValidationError:
                pass
        if valid is None:
            raise ProviderConfigurationError()
        request = valid
        if request.model is not None and request.model != self.settings.model:
            raise ProviderConfigurationError()
        output_limit = request.max_output_tokens or self.settings.max_output_tokens
        if output_limit > self.settings.max_output_tokens:
            raise ProviderConfigurationError()
        params = {
            "model": self.settings.model,
            "instructions": request.system_instructions,
            "input": [{"role": "user", "content": request.user_prompt}],
            "max_output_tokens": output_limit,
            "reasoning": {"effort": self.settings.reasoning_effort},
            "store": False, "stream": False, "background": False,
            "tools": [], "tool_choice": "none", "service_tier": "default",
            "truncation": "disabled",
            # No breakpoints: no cache reads/writes or cache-write charges.
            "prompt_cache_options": {"mode": "explicit"},
        }
        if request.temperature is not None:
            if (self.settings.reasoning_effort not in self.policy.temperature_efforts
                    or request.temperature > 2):
                raise ProviderConfigurationError()
            params["temperature"] = request.temperature
        if request.output_schema is not None:
            params["text"] = {"format": {
                "type": "json_schema", "name": "studioflow_output", "strict": True,
                "schema": structured_output_schema(request.output_schema),
            }}
        return params

    def estimate(self, request: GenerationRequest) -> RequestEstimate:
        """No I/O/key access. UTF-8 bytes + 1,024 tokens of protocol headroom.

        This intentionally overestimates ordinary text vs chars/4. The hidden
        service wrapper is not observable, so this remains an estimate, not a cap.
        """
        return self._estimate_parameters(self._parameters(request))

    def _estimate_parameters(self, params: dict) -> RequestEstimate:
        count = len(json.dumps(params, ensure_ascii=False).encode("utf-8")) + 1024
        if count > self.settings.max_estimated_input_tokens:
            raise ProviderConfigurationError()
        return RequestEstimate(
            model=self.settings.model, input_tokens=count,
            max_output_tokens=params["max_output_tokens"],
            estimated_usd=self.pricing.cost(count, params["max_output_tokens"]),
        )

    def _configured_client(self):
        if not self._allow_live:
            raise ProviderConfigurationError()
        if self._client is None:
            # Only this explicitly live path reads the key; never print its value.
            key = os.environ.get("OPENAI_API_KEY")
            if not key or not key.strip():
                raise AuthenticationError()
            self._client = sdk.OpenAI(
                api_key=key, base_url="https://api.openai.com/v1",
                max_retries=0, timeout=self.settings.timeout_seconds,
            )
        return self._client.with_options(max_retries=0, timeout=self.settings.timeout_seconds)

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        params = self._parameters(request)
        estimate = self._estimate_parameters(params)
        if self.ledger is None:
            raise ProviderConfigurationError()
        client = self._configured_client()
        reservation = self.ledger.reserve(
            self.budget_workflow_id, self.pricing, input_tokens=estimate.input_tokens,
            max_output_tokens=estimate.max_output_tokens,
        )
        error = None
        response = None
        try:
            response = client.responses.create(**params)
        except sdk.AuthenticationError:
            error = AuthenticationError()
        except sdk.RateLimitError as exc:
            error = InsufficientQuotaError() if exc.code == "insufficient_quota" else RateLimitError()
        except sdk.APITimeoutError:
            error = ProviderTimeoutError()
        except sdk.APIConnectionError:
            error = ProviderConnectionError()
        except sdk.APIStatusError as exc:
            if exc.code == "insufficient_quota":
                error = InsufficientQuotaError()
            elif exc.status_code >= 500:
                error = ProviderServiceError()
            else:
                error = RequestRejectedError()
        except sdk.APIResponseValidationError:
            error = InvalidResponseError()
        except sdk.OpenAIError:
            error = ProviderError()
        # Raise outside handlers: no private SDK exception in __context__.
        # Every ambiguous failure retains its pre-call reservation, even auth errors.
        if error is not None:
            raise error
        # The service may return a dated snapshot for the selected alias. A
        # different family has no known pricing here; retain the reservation.
        returned_model = getattr(response, "model", None)
        if (not isinstance(returned_model, str) or not re.fullmatch(
                re.escape(self.settings.model) + r"(?:-\d{4}-\d{2}-\d{2})?", returned_model)):
            raise InvalidResponseError()
        usage = self._usage(response)
        self.ledger.settle(reservation, usage)
        return self._map_response(response, usage)

    @staticmethod
    def _usage(response) -> TokenUsage | None:
        raw = getattr(response, "usage", None)
        if raw is None:
            return None
        try:
            # output_tokens ALREADY includes reasoning tokens; never add them again.
            return TokenUsage(input_tokens=getattr(raw, "input_tokens", None),
                              output_tokens=getattr(raw, "output_tokens", None))
        except (ValidationError, AttributeError):
            pass
        # Unusable counts remain unknown and keep the conservative reservation.
        return None

    @staticmethod
    def _map_response(response, usage: TokenUsage | None) -> GenerationResponse:
        mapped = None
        try:
            refused = any(
                part.type == "refusal" for item in response.output if item.type == "message"
                for part in item.content
            )
            status = response.status
            if refused:
                status = "refused"
            elif status == "incomplete":
                status = "length_limited"
            elif status != "completed":
                raise ValueError("Unsupported response status.")
            content = "" if refused else response.output_text
            # Preserve malformed JSON for the existing parser/usage observer.
            mapped = GenerationResponse(
                content=content, provider="openai", model=response.model,
                request_id=getattr(response, "_request_id", None) or response.id,
                status=status, usage=usage, is_simulated=False,
            )
        except (ValidationError, AttributeError, TypeError, ValueError):
            pass
        if mapped is None:
            raise InvalidResponseError()
        return mapped
