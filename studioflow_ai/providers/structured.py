"""Parse untrusted output without exposing Pydantic's input or validator text."""

from typing import TypeVar

from pydantic import BaseModel, ValidationError

from .contracts import GenerationResponse
from .errors import InvalidResponseError, ValidationIssue


ModelT = TypeVar("ModelT", bound=BaseModel)


def _field_names(schema: dict) -> set[str]:
    """Collect trusted field/alias names, never keys from the response payload."""
    names = set(schema.get("properties", {}))
    for value in schema.values():
        children = value if isinstance(value, list) else [value]
        for child in children:
            if isinstance(child, dict):
                names.update(_field_names(child))
    return names


def parse_structured_response(
    response: GenerationResponse, expected_model: type[ModelT]
) -> ModelT:
    """Validate completed JSON against the caller's contract, with no I/O.

    Contract validators still run. Cross-artifact validation belongs to a later
    VideoProject validation; the parser neither resolves external IDs nor checks
    evidence. Diagnostic messages/inputs/context can contain sensitive content,
    so retain only error types and locations (redacting payload-derived keys).
    """
    if response.status != "completed":
        raise InvalidResponseError()
    try:
        return expected_model.model_validate_json(response.content)
    except ValidationError as exc:
        field_names = _field_names(expected_model.model_json_schema())
        issues = tuple(
            ValidationIssue(
                location=tuple(
                    part if isinstance(part, int) or part in field_names else "<redacted>"
                    for part in error["loc"]
                ),
                error_type=error["type"],
            )
            for error in exc.errors(
                include_input=False, include_context=False, include_url=False
            )
        )
    # Raise outside the handler so even the exception context contains no raw
    # Pydantic error with the input embedded in it.
    raise InvalidResponseError(issues=issues)
