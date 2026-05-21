from __future__ import annotations

from copy import deepcopy
from typing import Any

from pydantic import BaseModel, ValidationError


def build_json_schema_response_format(
    model: type[BaseModel],
    *,
    name: str,
    strict: bool = True,
    require_all_properties: bool = False,
) -> dict[str, Any]:
    """Build an OpenAI/Ark-compatible native json_schema response_format."""
    schema = _normalize_schema_for_native_json_schema(
        model.model_json_schema(by_alias=True),
        require_all_properties=require_all_properties,
    )
    return {
        "type": "json_schema",
        "json_schema": {
            "name": name,
            "strict": strict,
            "schema": schema,
        },
    }


def validate_structured_payload(payload: dict[str, object], model: type[BaseModel]) -> dict[str, object] | None:
    try:
        return model.model_validate(payload).model_dump(mode="json", by_alias=True)
    except ValidationError:
        return None


def _normalize_schema_for_native_json_schema(schema: dict[str, Any], *, require_all_properties: bool) -> dict[str, Any]:
    cleaned = deepcopy(schema)
    _strip_unsupported_schema_noise(cleaned)
    _forbid_additional_properties(cleaned, require_all_properties=require_all_properties)
    return cleaned


def _strip_unsupported_schema_noise(node: Any) -> None:
    if isinstance(node, dict):
        for key in (
            "default",
            "title",
            "minimum",
            "maximum",
            "exclusiveMinimum",
            "exclusiveMaximum",
            "minItems",
            "maxItems",
            "minLength",
            "maxLength",
            "pattern",
            "format",
        ):
            node.pop(key, None)
        for value in node.values():
            _strip_unsupported_schema_noise(value)
    elif isinstance(node, list):
        for item in node:
            _strip_unsupported_schema_noise(item)


def _forbid_additional_properties(node: Any, *, require_all_properties: bool) -> None:
    if isinstance(node, dict):
        if node.get("type") == "object":
            node.setdefault("additionalProperties", False)
            properties = node.get("properties")
            if require_all_properties and isinstance(properties, dict):
                node["required"] = list(properties.keys())
        for value in node.values():
            _forbid_additional_properties(value, require_all_properties=require_all_properties)
    elif isinstance(node, list):
        for item in node:
            _forbid_additional_properties(item, require_all_properties=require_all_properties)
