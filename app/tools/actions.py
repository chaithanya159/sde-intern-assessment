"""The three tools that change something. Common shape for each:

  1. authorise (student or session)   2. validate every input   3. check the rules (policy.py)
  4. write the action log             5. only then change memory and answer

Step 4 comes before step 5 on purpose: if the log cannot be written, nothing has changed.
"""
from __future__ import annotations

import re
from typing import Any

from ..auth import require_session_access, resolve_student
from ..data_store import parse_datetime
from ..errors import INVALID_REQUEST, ToolError
from ..policy import check_reschedule
from ..registry import Context, register
from ..serializers import public_session
from ..text import is_storable

MAX_TEXT = 2000

_STUDENT_ID = {
    "type": "string",
    "description": "The student's id, e.g. 'ST009'. May be omitted only if the user has exactly one student; "
                   "otherwise ask the user which student they mean.",
}


def _who(ctx: Context) -> dict:
    return {"caller_id": ctx.caller.caller_id, "role": ctx.caller.role}


def _text(value: Any, field: str) -> str:
    text = value.strip()
    if not text:
        raise ToolError(INVALID_REQUEST, f"'{field}' must not be empty.")
    if not is_storable(text):
        raise ToolError(INVALID_REQUEST, f"'{field}' contains characters that cannot be stored; remove them.")
    if len(text) > MAX_TEXT:
        raise ToolError(INVALID_REQUEST, f"'{field}' is too long (limit {MAX_TEXT} characters); shorten it.")
    return text


# ----------------------------------------------------------------------------- reschedule_session
_ISO_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{3}|\.\d{6})?)?(Z|[+-]\d{2}:\d{2})$")


def _parse_new_datetime(value: str):
    message = (f"'new_datetime' must be a full ISO 8601 date and time WITH a UTC offset, for example "
               f"2026-12-28T17:30:00+05:30 (India time is +05:30). Do not guess a missing "
               "date, time or timezone: ask the user.")
    if not _ISO_DATETIME.match(value.strip()):
        raise ToolError(INVALID_REQUEST, message)
    try:
        return parse_datetime(value)
    except ValueError:
        raise ToolError(INVALID_REQUEST, message)


@register(
    "reschedule_session",
    "Move ONE scheduled mentor session to a new date and time. This really changes a family's calendar, so "
    "call it only after the user has clearly said which session (take the session_id from list_sessions) "
    "and the exact new date and time. Pass new_datetime as a full ISO 8601 timestamp with offset, e.g. "
    "2026-12-28T17:30:00+05:30 (India time is +05:30); never guess a missing time. Rules: the session must "
    "start at least 12 hours from now, and so must the new time; at most 3 reschedules per student per "
    "calendar month; no sessions from 30 December to 3 January; sessions that are past, completed or "
    "cancelled cannot be moved; the new time must not overlap another session of the same student. Nothing "
    "is sent to the mentor. On success it returns the updated session. A move that breaks a rule comes back "
    "as invalid_request naming the rule: tell the user why and ask for a different time.",
    {
        "type": "object",
        "required": ["session_id", "new_datetime"],
        "properties": {
            "session_id": {"type": "string", "description": "e.g. 'S005', from list_sessions."},
            "new_datetime": {"type": "string", "description": "New start, ISO 8601 with offset, e.g. 2026-12-28T17:30:00+05:30."},
        },
        "additionalProperties": False,
    },
)
def reschedule_session(ctx: Context, args: dict) -> dict:
    ds = ctx.ds
    session = require_session_access(ds, ctx.caller, args["session_id"])
    new_start = _parse_new_datetime(args["new_datetime"])
    check_reschedule(ds, session, new_start)

    ctx.store.append_action({
        "action": "reschedule_session", "at": ds.now.isoformat(), **_who(ctx),
        "session_id": session["session_id"], "student_id": session["student_id"],
        "from": session["start"], "to": new_start.isoformat(),
    })
    ds.reschedules.append({"session_id": session["session_id"], "student_id": session["student_id"],
                           "from": session["start"], "to": new_start.isoformat(), "month": ds.now.strftime("%Y-%m")})
    session["start_dt"] = new_start
    session["start"] = new_start.isoformat()
    return {"session": public_session(session)}


# ----------------------------------------------------------------------------- escalate_to_coach
def _snake(value: str) -> str:
    reason = re.sub(r"[^a-z0-9]+", "_", value.casefold()).strip("_")
    if not reason or len(reason) > 60:
        raise ToolError(INVALID_REQUEST, "'reason' must be a short label such as mentor_change or complaint.")
    return reason


@register(
    "escalate_to_coach",
    "Create a follow-up task for the student's coach (the coach is looked up automatically). Use it when a "
    "person is needed: the user wants to change mentor, has a complaint or a scheduling problem, is worried "
    "about the student, or asks for something no other tool can do. Pass student_id, a short snake_case "
    "'reason' label (for example mentor_change, schedule_conflict, complaint, wellbeing_concern, "
    "payment_query, other) and a 'summary' of 1 to 3 sentences with everything the coach needs, because the "
    "coach cannot see this chat. The coach is not messaged instantly; they see the task. On success it "
    "returns a task_id: tell the user the request was passed to the coach, not that it is solved. Do not "
    "use it for plain feedback (use log_feedback).",
    {
        "type": "object",
        "required": ["reason", "summary"],
        "properties": {
            "student_id": _STUDENT_ID,
            "reason": {"type": "string", "description": "Short label, e.g. mentor_change."},
            "summary": {"type": "string", "description": "What the coach needs to know and do, in 1-3 sentences."},
        },
        "additionalProperties": False,
    },
)
def escalate_to_coach(ctx: Context, args: dict) -> dict:
    ds = ctx.ds
    student = resolve_student(ds, ctx.caller, args.get("student_id"))
    reason = _snake(args["reason"])
    summary = _text(args["summary"], "summary")

    task_id = f"T-{len(ds.tasks) + 1:04d}"
    task = {"task_id": task_id, "student_id": student["student_id"],
            "coach_id": student["coach_id"], "reason": reason}  # coach comes from the record, never from the caller
    ctx.store.append_action({"action": "escalate_to_coach", "at": ds.now.isoformat(), **_who(ctx),
                             **task, "summary": summary})
    ds.tasks.append({**task, "summary": summary, "created_by": _who(ctx)})
    return {"task": task}


# ----------------------------------------------------------------------------- log_feedback
@register(
    "log_feedback",
    "Record feedback or a complaint from the user in the student's file, in the user's own words. Use it "
    "when the user wants something noted (about a workshop, a session, the app) and no one needs to act "
    "right away; if they want a person to follow up, use escalate_to_coach instead. Pass student_id and "
    "the feedback as 'text'. Returns a feedback_id: tell the user it was recorded, not that anyone has "
    "responded.",
    {
        "type": "object",
        "required": ["text"],
        "properties": {
            "student_id": _STUDENT_ID,
            "text": {"type": "string", "description": "The feedback, in the user's words."},
        },
        "additionalProperties": False,
    },
)
def log_feedback(ctx: Context, args: dict) -> dict:
    ds = ctx.ds
    student = resolve_student(ds, ctx.caller, args.get("student_id"))
    text = _text(args["text"], "text")

    feedback = {"feedback_id": f"FB-{len(ds.feedback) + 1:04d}", "student_id": student["student_id"]}
    ctx.store.append_action({"action": "log_feedback", "at": ds.now.isoformat(), **_who(ctx),
                             **feedback, "text": text})
    ds.feedback.append({**feedback, "text": text, "created_by": _who(ctx)})
    return {"feedback": feedback}
