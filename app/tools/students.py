from __future__ import annotations

from ..auth import visible_students
from ..registry import Context, register
from ..serializers import public_student

SCHEMA = {
    "type": "object",
    "properties": {
        "name": {
            "type": "string",
            "description": "Optional. Part of a student's name, e.g. 'Kabir' or 'Sethi'. Case-insensitive.",
        }
    },
    "additionalProperties": False,
}

DESCRIPTION = (
    "List the students the current user is allowed to act for. A parent gets their children, a teen "
    "gets themselves, a coach gets their assigned students. Call this first whenever you need a "
    "student_id (for example when the user mentions a child by name). Optional 'name' narrows the "
    "list; each word must match the start of a first or last name. Several students can match, "
    "so ask the user which one they mean. An empty list means no linked student matches; "
    "never guess an id."
)


def _name_matches(query_words: list[str], name: str) -> bool:
    name_words = name.casefold().split()
    return all(any(w.startswith(q) for w in name_words) for q in query_words)


@register("list_students", DESCRIPTION, SCHEMA)
def list_students(ctx: Context, args: dict) -> dict:
    students = visible_students(ctx.ds, ctx.caller)  # the filter below can only narrow THIS list
    query = args.get("name")
    if query and query.strip():
        words = query.casefold().split()
        students = [s for s in students if _name_matches(words, s["name"])]
    return {"students": [public_student(s) for s in students]}
