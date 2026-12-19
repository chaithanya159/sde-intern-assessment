from __future__ import annotations

from ..auth import resolve_student
from ..registry import Context, register
from ..serializers import public_session

SCHEMA = {
    "type": "object",
    "properties": {
        "student_id": {
            "type": "string",
            "description": "The student's id, e.g. 'ST001'. May be omitted only if the user has exactly one student.",
        },
        "status": {
            "type": "string",
            "enum": ["upcoming", "past"],
            "description": "'upcoming' or 'past'. Omit to get every session, including cancelled ones.",
        },
    },
    "additionalProperties": False,
}

DESCRIPTION = (
    "List a student's mentor sessions, earliest first. status='upcoming' returns sessions that are still "
    "scheduled and have not started yet; status='past' returns sessions that have already started (they "
    "took place); omit status to get everything, including cancelled sessions. Use it for 'when is my next "
    "session?' or 'what did we cover last time?'. Times are ISO 8601 in India time (+05:30). 'summary' is "
    "the recap written for the family and is null when there is none. This tool changes nothing: to move a "
    "session, take its session_id from here and call reschedule_session. Pass student_id (use list_students "
    "to find it); it may be omitted only when the user has a single student."
)


def _is_upcoming(session: dict, now) -> bool:
    return session["status"] == "scheduled" and session["start_dt"] >= now


def _is_past(session: dict, now) -> bool:
    # A cancelled session never took place, so it is neither past nor upcoming.
    return session["start_dt"] < now and session["status"] != "cancelled"


def _reported_status(session: dict, now) -> str:
    # The sheet sometimes forgets to mark a finished session as completed. When a session is in the
    # past, still says 'scheduled', and has a recap written for the family, it clearly took place.
    if session["status"] == "scheduled" and session["start_dt"] < now and session["summary_for_family"]:
        return "completed"
    return session["status"]


@register("list_sessions", DESCRIPTION, SCHEMA)
def list_sessions(ctx: Context, args: dict) -> dict:
    student = resolve_student(ctx.ds, ctx.caller, args.get("student_id"))
    now = ctx.ds.now
    mine = [s for s in ctx.ds.sessions.values() if s["student_id"] == student["student_id"]]

    wanted = args.get("status")
    if wanted == "upcoming":
        mine = [s for s in mine if _is_upcoming(s, now)]
    elif wanted == "past":
        mine = [s for s in mine if _is_past(s, now)]

    mine.sort(key=lambda s: (s["start_dt"], s["session_id"]))
    return {"sessions": [public_session(s, _reported_status(s, now)) for s in mine]}
