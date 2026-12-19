from __future__ import annotations

from ..auth import resolve_student
from ..errors import NOT_FOUND, ToolError
from ..registry import Context, register
from ..serializers import public_roadmap

SCHEMA = {
    "type": "object",
    "properties": {
        "student_id": {
            "type": "string",
            "description": "The student's id, e.g. 'ST001'. May be omitted only if the user has exactly one student.",
        }
    },
    "additionalProperties": False,
}

DESCRIPTION = (
    "Get a student's roadmap: their yearly goals, each split into milestones with a status "
    "(done, in_progress or not_started) and a due date. Use it for questions like 'what is left on "
    "the roadmap?' or 'is the prototype finished?'. Statuses are as of the roadmap's 'updated_at' date "
    "and can lag behind the progress log. If the result contains 'notes', a later progress entry "
    "contradicts a status: tell the user that status is unconfirmed and suggest checking with the coach. "
    "Pass student_id (use list_students to find it); it may be omitted only when the user has a single "
    "student. A not_found error means this student has no roadmap yet."
)

# Words in a progress entry that say a milestone is NOT finished.
_NOT_FINISHED = ("pending", "not submitted", "not done", "not completed", "incomplete", "not finished")


def _conflicting_notes(ds, roadmap: dict) -> list[str]:
    """Flag (never rewrite) 'done' milestones that a NEWER progress entry says are unfinished."""
    notes = []
    for goal in roadmap["goals"]:
        for milestone in goal["milestones"]:
            if milestone["status"] != "done":
                continue
            title = milestone["title"].casefold()
            for entry in ds.progress:
                text = entry["text"].casefold()
                if (entry["student_id"] == roadmap["student_id"] and entry["date"] > roadmap["updated_at"]
                        and title in text and any(w in text for w in _NOT_FINISHED)):
                    notes.append(
                        f"Milestone '{milestone['title']}' ({milestone['milestone_id']}) is marked done on the roadmap "
                        f"(last updated {roadmap['updated_at']}), but a later progress entry ({entry['log_id']}, "
                        f"{entry['date']}) says it is still pending. Treat its status as unconfirmed."
                    )
    return notes


@register("get_roadmap", DESCRIPTION, SCHEMA)
def get_roadmap(ctx: Context, args: dict) -> dict:
    student = resolve_student(ctx.ds, ctx.caller, args.get("student_id"))
    roadmap = ctx.ds.roadmaps.get(student["student_id"])
    if roadmap is None:
        raise ToolError(NOT_FOUND, f"Student {student['student_id']} has no roadmap yet.")
    data = public_roadmap(roadmap)
    notes = _conflicting_notes(ctx.ds, roadmap)
    if notes:
        data["notes"] = notes
    return data
