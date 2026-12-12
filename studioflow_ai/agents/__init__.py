"""Specialized workers built on the provider interface, without orchestration."""

from .research import ResearchAgent, ResearchInputError, ResearchRequest, ResearchResult

__all__ = ["ResearchAgent", "ResearchInputError", "ResearchRequest", "ResearchResult"]
