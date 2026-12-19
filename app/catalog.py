"""What GET /tools publishes: for each tool, a name, a description and an argument schema.

The error guidance is generated from the schema, not typed by hand per tool: a tool that takes a
student_id can return forbidden / not_found / needs_clarification, one that takes a session_id can
return forbidden / not_found, and every tool can return invalid_request. That way the published
text cannot drift away from what the tool really does.
"""
from __future__ import annotations

from .registry import TOOLS, Tool

# The order used in the brief.
ORDER = ("list_students", "get_roadmap", "list_sessions", "get_progress", "search_faqs",
         "reschedule_session", "escalate_to_coach", "log_feedback")

ERROR_HELP = {
    "forbidden": "forbidden: this user may not access that student or session. Do not retry or try other ids; "
                 "tell the user you cannot help with it.",
    "not_found": "not_found: no such student or session. Do not guess ids "
                 "(list_students and list_sessions show valid ones).",
    "invalid_request": "invalid_request: an argument is missing or malformed, or a programme rule blocks the "
                       "request. The message says which, and nothing was changed. Correct it or explain the "
                       "reason to the user; never repeat the same call.",
    "needs_clarification": "needs_clarification: the user has several students and student_id was omitted. "
                           "Ask the user which one (the message lists them), then call again.",
}


def error_codes(tool: Tool) -> list[str]:
    properties = tool.schema.get("properties", {})
    codes = {"invalid_request"}
    if "student_id" in properties or "session_id" in properties:
        codes |= {"forbidden", "not_found"}
    if "student_id" in properties and "student_id" not in tool.schema.get("required", []):
        codes.add("needs_clarification")
    return [c for c in ERROR_HELP if c in codes]  # ERROR_HELP's order is the display order


def describe(tool: Tool) -> str:
    return f"{tool.description} Errors: " + " ".join(ERROR_HELP[c] for c in error_codes(tool))


def tool_catalog() -> list[dict]:
    rank = {name: i for i, name in enumerate(ORDER)}
    tools = sorted(TOOLS.values(), key=lambda t: (rank.get(t.name, len(ORDER)), t.name))
    return [
        {
            "name": t.name,
            "description": describe(t),
            "input_schema": t.schema,
            "parameters": t.schema,  # the same schema under the other name model APIs commonly use
        }
        for t in tools
    ]
