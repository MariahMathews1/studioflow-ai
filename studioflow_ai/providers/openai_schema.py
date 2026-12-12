"""Narrow API-only projection of Pydantic JSON Schema; local models are unchanged."""

from copy import deepcopy

from .errors import ProviderConfigurationError


SUPPORTED_FORMATS = {
    "date-time", "time", "date", "duration", "email", "hostname", "ipv4", "ipv6", "uuid",
}
SUPPORTED_KEYWORDS = {
    "$defs", "$ref", "type", "properties", "required", "additionalProperties",
    "items", "anyOf", "enum", "title", "description", "format", "pattern",
    "minLength", "maxLength", "minimum", "maximum", "exclusiveMinimum",
    "exclusiveMaximum", "multipleOf", "minItems", "maxItems",
}


def structured_output_schema(original: dict) -> dict:
    """Require every API property, close objects, drop defaults and URI format.

    Nullable fields retain their original null union. A default alone does not
    make a field nullable. Unknown schema constructs fail closed, rather than
    silently dropping constraints. UUID/date/numeric/length rules are supported
    by the selected base model. HttpUrl's URI format is validated locally.
    """
    schema = deepcopy(original)
    if schema.get("type") != "object" or "anyOf" in schema:
        raise ProviderConfigurationError()

    def visit(node: dict) -> None:
        node.pop("default", None)
        if "const" in node:
            node["enum"] = [node.pop("const")]
        if node.get("format") not in SUPPORTED_FORMATS:
            if "format" in node and node["format"] != "uri":
                raise ProviderConfigurationError()
            node.pop("format", None)
        if set(node) - SUPPORTED_KEYWORDS:
            raise ProviderConfigurationError()
        if "$ref" in node and not node["$ref"].startswith("#/$defs/"):
            raise ProviderConfigurationError()
        if node.get("type") == "object":
            if node.get("additionalProperties") not in (None, False):
                raise ProviderConfigurationError()
            properties = node.get("properties", {})
            node["required"] = list(properties)
            node["additionalProperties"] = False
        for key in ("properties", "$defs"):
            for child in node.get(key, {}).values():
                visit(child)
        if "items" in node:
            visit(node["items"])
        for child in node.get("anyOf", []):
            visit(child)

    try:
        visit(schema)
    except (TypeError, AttributeError, RecursionError):
        schema = None
    if schema is None:
        raise ProviderConfigurationError()
    return schema
