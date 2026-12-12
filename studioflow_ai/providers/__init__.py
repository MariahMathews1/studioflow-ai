"""Provider interface, offline mocks, opt-in OpenAI execution, and safe validation."""

from .contracts import GenerationRequest, GenerationResponse, TokenUsage
from .errors import (
    AuthenticationError,
    InvalidResponseError,
    MockResponsesExhaustedError,
    ProviderError,
    ProviderTimeoutError,
    RateLimitError,
    ValidationIssue,
    BudgetExceededError, InsufficientQuotaError, ProviderConfigurationError,
    ProviderConnectionError, ProviderServiceError, RequestRejectedError, SpendingLedgerError,
)
from .interface import AIProvider
from .mock import MockAIProvider
from .structured import parse_structured_response
from .budget import BudgetLimits, ModelPricing, SpendingLedger, SpendingRecord, TERRA_PRICING
from .openai import OpenAIModelPolicy, OpenAIProvider, OpenAISettings, RequestEstimate

__all__ = [
    "AIProvider",
    "AuthenticationError",
    "GenerationRequest",
    "GenerationResponse",
    "InvalidResponseError",
    "MockAIProvider",
    "MockResponsesExhaustedError",
    "ProviderError",
    "ProviderTimeoutError",
    "RateLimitError",
    "TokenUsage",
    "ValidationIssue",
    "parse_structured_response",
    "BudgetExceededError", "BudgetLimits", "InsufficientQuotaError", "ModelPricing",
    "OpenAIModelPolicy", "OpenAIProvider", "OpenAISettings", "ProviderConfigurationError",
    "ProviderConnectionError", "ProviderServiceError", "RequestEstimate", "RequestRejectedError",
    "SpendingLedger", "SpendingLedgerError", "SpendingRecord", "TERRA_PRICING",
]
