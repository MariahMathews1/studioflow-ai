"""Visual composition contracts, catalog, validation and the Phase 5.3 worker."""

from studioflow_ai.visual.catalog import (
    CATALOG_SCHEMA, COMPONENTS, catalog_document, composition_json_schema, outline_json_schema,
)
from studioflow_ai.visual.contracts import (
    CATALOG_VERSION, COMPOSITION_SCHEMA, PROPS_MODELS, StoryboardOutline, VisualComposition, VisualElement,
)
from studioflow_ai.visual.validation import (
    RULE_CODES, Issue, ValidationReport, check_rules, outline_from_storyboard, parse_composition,
    validate_composition,
)
from .agent import VisualCompositionAgent, VisualCompositionRequest, VisualCompositionResult

__all__ = [
    "CATALOG_SCHEMA", "CATALOG_VERSION", "COMPONENTS", "COMPOSITION_SCHEMA", "PROPS_MODELS", "RULE_CODES", "Issue",
    "StoryboardOutline", "ValidationReport", "VisualComposition", "VisualElement", "catalog_document",
    "check_rules", "composition_json_schema", "outline_from_storyboard", "outline_json_schema",
    "parse_composition", "validate_composition",
    "VisualCompositionAgent", "VisualCompositionRequest", "VisualCompositionResult",
]
