"""The one path every tool call takes. The order is fixed and the same for every tool:

  1. the tool must exist                     -> not_found
  2. the body must be a JSON object          -> invalid_request
  3. identify the caller (id + role)         -> invalid_request / forbidden
  4. validate `args` against the tool schema -> invalid_request
  5. run the handler, which authorises the student/session it is asked about
     and applies the tool's own rules        -> forbidden / not_found / ... / ok

Identity is checked before args, so a caller we do not recognise learns nothing about the tools.
"""
from __future__ import annotations

from typing import Any

from . import tools  # noqa: F401  (importing registers every tool)
from .auth import identify_caller
from .data_store import Store
from .errors import INVALID_REQUEST, NOT_FOUND, ToolError
from .registry import TOOLS, Context
from .text import safe_name
from .validation import validate_args


def success(data: dict) -> dict:
    return {"ok": True, "data": data}


def failure(code: str, message: str) -> dict:
    return {"ok": False, "error": {"code": code, "message": message}}


def _execute(store: Store, tool_name: str, body: Any) -> dict:
    tool = TOOLS.get(tool_name)
    if tool is None:
        raise ToolError(NOT_FOUND, f"Unknown tool {safe_name(tool_name)}. Available tools: {', '.join(sorted(TOOLS))}.")
    if not isinstance(body, dict):
        raise ToolError(INVALID_REQUEST, "The request body must be a JSON object with 'caller_id', 'role' and 'args'.")

    caller = identify_caller(store.data, body.get("caller_id"), body.get("role"))
    raw_args = body.get("args")
    args = validate_args(tool.schema, {} if raw_args is None else raw_args)
    return tool.handler(Context(store, caller), args)


def run_tool(store: Store, tool_name: str, body: Any) -> dict:
    """Always returns an envelope. Unexpected exceptions are NOT caught here (see main.py)."""
    try:
        return success(_execute(store, tool_name, body))
    except ToolError as err:
        return failure(err.code, err.message)
