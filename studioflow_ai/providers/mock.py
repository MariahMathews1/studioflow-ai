"""Deterministic in-memory provider. No network, credentials, or tokenization."""

from collections.abc import Sequence

from .contracts import GenerationRequest, GenerationResponse, TokenUsage
from .errors import MockResponsesExhaustedError, ProviderError


class MockAIProvider:
    """Consume one configured outcome per call, including simulated failures.

    Strings use mock-v1 and completed status. Full envelopes allow tests to
    configure usage, status, model, and IDs. All returned metadata is labeled
    as simulated, regardless of the configured envelope's origin.
    """

    def __init__(
        self, responses: Sequence[str | GenerationResponse | ProviderError]
    ) -> None:
        self._responses = tuple(
            outcome.model_copy(deep=True)
            if isinstance(outcome, GenerationResponse)
            else outcome
            for outcome in responses
        )
        if any(
            not isinstance(outcome, (str, GenerationResponse, ProviderError))
            for outcome in self._responses
        ):
            raise TypeError("Mock outcomes must be strings, responses, or provider errors.")
        self._requests: list[GenerationRequest] = []
        self._next = 0

    @property
    def requests(self) -> tuple[GenerationRequest, ...]:
        """Return isolated snapshots of all calls, including failed calls."""
        return tuple(request.model_copy(deep=True) for request in self._requests)

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        self._requests.append(request.model_copy(deep=True))
        if self._next >= len(self._responses):
            raise MockResponsesExhaustedError()
        outcome = self._responses[self._next]
        self._next += 1
        if isinstance(outcome, ProviderError):
            raise outcome
        if isinstance(outcome, str):
            return GenerationResponse(
                content=outcome,
                provider="mock",
                model="mock-v1",
                status="completed",
                request_id=f"mock-{self._next}",
                is_simulated=True,
            )

        data = outcome.model_dump()
        data.update(provider="mock", is_simulated=True)
        if outcome.usage is not None:
            data["usage"] = TokenUsage(
                input_tokens=outcome.usage.input_tokens,
                output_tokens=outcome.usage.output_tokens,
                is_simulated=True,
            )
        return GenerationResponse.model_validate(data)
