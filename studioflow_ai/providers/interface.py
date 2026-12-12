"""A structural interface: providers need no shared implementation or SDK."""

from typing import Protocol

from .contracts import GenerationRequest, GenerationResponse


class AIProvider(Protocol):
    def generate(self, request: GenerationRequest) -> GenerationResponse:
        """Generate once, or raise ProviderError; implementations must not retry."""
        ...
