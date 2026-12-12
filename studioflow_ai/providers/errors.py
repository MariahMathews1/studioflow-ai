"""Safe provider failures with advisory retry classification, never raw payloads."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ValidationIssue:
    location: tuple[str | int, ...]
    error_type: str


class ProviderError(Exception):
    retryable = False
    message = "Provider request failed."

    def __init__(self) -> None:
        # Accept no arbitrary SDK messages, prompts, credentials, or response text.
        super().__init__(self.message)


class AuthenticationError(ProviderError):
    message = "Provider authentication failed."


class RateLimitError(ProviderError):
    retryable = True
    message = "Provider rate limit reached."


class ProviderTimeoutError(ProviderError):
    retryable = True
    message = "Provider request timed out."


class InvalidResponseError(ProviderError):
    message = "Provider response was incomplete or failed validation."

    def __init__(self, *, issues: tuple[ValidationIssue, ...] = ()) -> None:
        self.issues = issues
        super().__init__()


class MockResponsesExhaustedError(ProviderError):
    message = "No configured mock responses remain."


class ProviderConfigurationError(ProviderError):
    message = "Provider configuration or request parameters are unsupported."


class RequestRejectedError(ProviderError):
    message = "Provider rejected the request."


class InsufficientQuotaError(ProviderError):
    message = "Provider quota is unavailable."


class ProviderConnectionError(ProviderError):
    retryable = True
    message = "Provider connection failed; remote usage may be unknown."


class ProviderServiceError(ProviderError):
    retryable = True
    message = "Provider service is temporarily unavailable."


class BudgetExceededError(ProviderError):
    message = "Local spending allowance or generation call limit would be exceeded."


class SpendingLedgerError(ProviderError):
    message = "Local spending records are unavailable or inconsistent; generation is blocked."
