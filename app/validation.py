"""Checks a tool's `args` against that tool's JSON schema, before any handler runs.

Deliberately small: it supports exactly what our schemas use (string/integer, required,
enum, no unknown keys) and writes error messages a model can act on.
"""
from __future__ import annotations

from typing import Any

from .errors import INVALID_REQUEST, ToolError
from .text import safe_name

_PY_TYPES = {"string": str, "integer": int, "boolean": bool, "object": dict, "array": list}


def _is_type(value: Any, expected: str) -> bool:
    if expected == "integer" and isinstance(value, bool):
        return False  # True is an int in Python; it is not a valid integer argument here
    return isinstance(value, _PY_TYPES[expected])


def validate_args(schema: dict, args: Any) -> dict:
    """Return the cleaned args (optional keys that were null are dropped) or raise invalid_request."""
    if not isinstance(args, dict):
        raise ToolError(INVALID_REQUEST, "'args' must be a JSON object.")
    properties = schema.get("properties", {})
    required = schema.get("required", [])

    unknown = sorted(set(args) - set(properties))
    if unknown:
        allowed = ", ".join(properties) or "none"
        shown = ", ".join(safe_name(k) for k in unknown[:5])
        raise ToolError(INVALID_REQUEST, f"Unknown argument(s): {shown}. Allowed arguments: {allowed}.")

    cleaned: dict = {}
    for key, spec in properties.items():
        value = args.get(key)
        if value is None:  # missing and null mean the same thing
            if key in required:
                raise ToolError(INVALID_REQUEST, f"Missing required argument '{key}'.")
            continue
        expected = spec.get("type")
        if expected and not _is_type(value, expected):
            raise ToolError(INVALID_REQUEST, f"Argument '{key}' must be of type {expected}.")
        if "enum" in spec and value not in spec["enum"]:
            options = ", ".join(repr(o) for o in spec["enum"])
            raise ToolError(INVALID_REQUEST, f"Argument '{key}' must be one of: {options}.")
        cleaned[key] = value
    return cleaned
