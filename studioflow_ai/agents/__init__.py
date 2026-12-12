"""Specialized workers built on the provider interface, without orchestration."""

from .research import ResearchAgent, ResearchInputError, ResearchRequest, ResearchResult
from .scriptwriting import (
    ScriptwritingAgent,
    ScriptwritingInputError,
    ScriptwritingRequest,
    ScriptwritingResult,
)

__all__ = [
    "ResearchAgent", "ResearchInputError", "ResearchRequest", "ResearchResult",
    "ScriptwritingAgent", "ScriptwritingInputError",
    "ScriptwritingRequest", "ScriptwritingResult",
]
