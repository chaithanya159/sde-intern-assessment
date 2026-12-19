"""Programme rules for rescheduling, enforced in ONE place.

Source of each rule (the FAQ is the programme's own statement of policy):
  * F017 (2026-09-01) - at least 12 hours' notice, at most 3 reschedules a month per student.
    It replaces the older F002 (24 hours, 2 a month), which the loader has already dropped.
  * F016 - no sessions from 30 December to 3 January.
If the FAQ changes, change the constants here.

Every refusal is an `invalid_request` whose message says which rule was broken and what to do next.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from .data_store import IST, Dataset
from .errors import INVALID_REQUEST, ToolError

NOTICE = timedelta(hours=12)
MAX_RESCHEDULES_PER_MONTH = 3
MAX_AHEAD = timedelta(days=366)  # not a programme rule: a guard against year typos such as 2062


def in_winter_break(day: date) -> bool:
    """30 Dec to 3 Jan, every year."""
    return (day.month == 12 and day.day >= 30) or (day.month == 1 and day.day <= 3)


def _fmt(moment: datetime) -> str:
    return moment.astimezone(IST).strftime("%a %d %b %Y, %H:%M IST")


def _refuse(message: str) -> ToolError:
    return ToolError(INVALID_REQUEST, message + " The session was NOT changed.")


def reschedules_this_month(ds: Dataset, student_id: str) -> int:
    month = ds.now.strftime("%Y-%m")
    return sum(1 for r in ds.reschedules if r["student_id"] == student_id and r["month"] == month)


def check_reschedule(ds: Dataset, session: dict, new_start: datetime) -> None:
    """Raise ToolError unless moving `session` to `new_start` is allowed. Changes nothing."""
    now = ds.now

    if session["status"] == "cancelled":
        raise _refuse(f"Session {session['session_id']} is cancelled and cannot be rescheduled.")
    if session["status"] == "completed":
        raise _refuse(f"Session {session['session_id']} has already taken place and cannot be rescheduled.")
    if session["start_dt"] <= now:
        raise _refuse(f"Session {session['session_id']} ({_fmt(session['start_dt'])}) has already started or passed.")
    if session["start_dt"] - now < NOTICE:
        raise _refuse(f"Session {session['session_id']} starts at {_fmt(session['start_dt'])}, which is less than "
                      "12 hours from now. Sessions can only be rescheduled with at least 12 hours' notice. "
                      "Suggest the user contacts their coach.")

    if new_start < now + NOTICE:
        raise _refuse(f"The new time {_fmt(new_start)} is too soon: it must be at least 12 hours from now "
                      f"({_fmt(now)}). Ask the user for a later time.")
    if new_start > now + MAX_AHEAD:
        raise _refuse(f"The new time {_fmt(new_start)} is more than a year from now. Check the date, "
                      "especially the year, with the user.")
    if new_start == session["start_dt"]:
        raise _refuse(f"Session {session['session_id']} is already scheduled for {_fmt(new_start)}.")
    if in_winter_break(new_start.astimezone(IST).date()):
        raise _refuse(f"{_fmt(new_start)} falls in the winter break (30 December to 3 January): "
                      "there are no sessions then. Ask the user for another date.")

    new_end = new_start + timedelta(minutes=session["duration_min"])
    for other in ds.sessions.values():
        if (other["student_id"] != session["student_id"] or other["session_id"] == session["session_id"]
                or other["status"] != "scheduled"):
            continue
        other_end = other["start_dt"] + timedelta(minutes=other["duration_min"])
        if new_start < other_end and other["start_dt"] < new_end:
            raise _refuse(f"The new time overlaps the student's session {other['session_id']} "
                          f"({_fmt(other['start_dt'])}). Ask the user for a different time.")

    used = reschedules_this_month(ds, session["student_id"])
    if used >= MAX_RESCHEDULES_PER_MONTH:
        raise _refuse(f"This student has already used all {MAX_RESCHEDULES_PER_MONTH} reschedules allowed "
                      "this month. Suggest the user contacts their coach.")
