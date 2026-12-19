from __future__ import annotations

import re
from datetime import date
from typing import Any

from ..auth import resolve_student
from ..errors import INVALID_REQUEST, ToolError
from ..registry import Context, register
from ..serializers import public_progress

SCHEMA = {
    "type": "object",
    "properties": {
        "student_id": {
            "type": "string",
            "description": "The student's id, e.g. 'ST012'. May be omitted only if the user has exactly one student.",
        },
        "from": {"type": "string", "description": "Optional start date, YYYY-MM-DD, inclusive."},
        "to": {"type": "string", "description": "Optional end date, YYYY-MM-DD, inclusive."},
    },
    "additionalProperties": False,
}

DESCRIPTION = (
    "Get a student's dated progress entries (notes the coach logs after check-ins), earliest first. "
    "Optional 'from' and 'to' (YYYY-MM-DD, both inclusive) limit the date range; omit both for all "
    "entries. Use it for 'how has she been doing lately?' or 'what happened in November?'. Dates must be "
    "written YYYY-MM-DD: convert phrases like 'last month' yourself and never guess a date. An empty list "
    "means there are no entries in that range. Pass student_id (use list_students to find it); it may be "
    "omitted only when the user has a single student."
)

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _bound(value: Any, name: str):
    if value is None:
        return None
    text = value.strip()
    try:
        if not _ISO_DATE.match(text):
            raise ValueError
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise ToolError(INVALID_REQUEST, f"'{name}' must be a real calendar date written YYYY-MM-DD.")


@register("get_progress", DESCRIPTION, SCHEMA)
def get_progress(ctx: Context, args: dict) -> dict:
    student = resolve_student(ctx.ds, ctx.caller, args.get("student_id"))
    start, end = _bound(args.get("from"), "from"), _bound(args.get("to"), "to")
    if start and end and start > end:
        raise ToolError(INVALID_REQUEST, f"'from' ({start}) is after 'to' ({end}).")

    entries = [
        e for e in ctx.ds.progress  # already sorted by (date, log_id) at load time
        if e["student_id"] == student["student_id"]
        and (start is None or e["date"] >= start)
        and (end is None or e["date"] <= end)
    ]
    return {"entries": [public_progress(e) for e in entries]}
