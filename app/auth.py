"""Authorization: the single place that decides who may touch which student.

Source of truth is students.json (parent_ids, coach_id); the loader reports any
disagreement with parents.json / coaches.json. Every tool must go through
`identify_caller` and then `require_student_access` / `require_session_access`.
Nothing a tool receives in `args` is trusted until it has passed through here.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from .data_store import Dataset, clean_id
from .errors import FORBIDDEN, INVALID_REQUEST, NEEDS_CLARIFICATION, NOT_FOUND, ToolError
from .text import safe_id

ROLES = ("teen", "parent", "coach")


@dataclass(frozen=True)
class Caller:
    caller_id: str
    role: str
    student_ids: frozenset  # exactly the students this caller may act for


def _clean_required_id(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ToolError(INVALID_REQUEST, f"'{field_name}' is required and must be a non-empty string.")
    return clean_id(value)


def identify_caller(ds: Dataset, caller_id: Any, role: Any) -> Caller:
    """Turn the (caller_id, role) pair into a Caller with a fixed set of allowed students."""
    if not isinstance(role, str) or role.strip().lower() not in ROLES:
        raise ToolError(INVALID_REQUEST, "'role' must be one of: teen, parent, coach.")
    role = role.strip().lower()
    cid = _clean_required_id(caller_id, "caller_id")

    allowed: Optional[set] = None  # None = not a recognised account for this role
    if role == "teen":
        if cid in ds.students:
            allowed = {cid}
    elif role == "parent":
        if cid in ds.parents:
            allowed = {sid for sid, s in ds.students.items() if cid in s["parent_ids"]}
    else:
        if cid in ds.coaches:
            allowed = {sid for sid, s in ds.students.items() if s["coach_id"] == cid}

    if allowed is None:
        raise ToolError(FORBIDDEN, f"The caller is not a recognised {role} account.")
    return Caller(cid, role, frozenset(allowed))


def visible_students(ds: Dataset, caller: Caller) -> list[dict]:
    return [ds.students[sid] for sid in sorted(caller.student_ids)]


def require_student_access(ds: Dataset, caller: Caller, student_id: Any) -> dict:
    """Return the student record, or raise. Unknown id -> not_found; not yours -> forbidden."""
    sid = _clean_required_id(student_id, "student_id")
    if sid not in ds.students:
        raise ToolError(NOT_FOUND, f"No student with id {safe_id(sid)}.")
    if sid not in caller.student_ids:
        raise ToolError(FORBIDDEN, f"This caller is not allowed to access student {sid}. "
                                   "Do not retry for this student; tell the user you cannot help with it.")
    return ds.students[sid]


def require_session_access(ds: Dataset, caller: Caller, session_id: Any) -> dict:
    """Sessions are authorised through their student. The error never names the student."""
    sid = _clean_required_id(session_id, "session_id")
    session = ds.sessions.get(sid)
    if session is None:
        raise ToolError(NOT_FOUND, f"No session with id {safe_id(sid)}.")
    if session["student_id"] not in caller.student_ids:
        raise ToolError(FORBIDDEN, f"This caller is not allowed to access session {sid}. "
                                   "Do not retry for this session; tell the user you cannot help with it.")
    return session


def resolve_student(ds: Dataset, caller: Caller, student_id: Any = None) -> dict:
    """Like require_student_access, but an omitted student_id is resolved only when unambiguous."""
    if student_id is None or (isinstance(student_id, str) and not student_id.strip()):
        ids = sorted(caller.student_ids)
        if not ids:
            raise ToolError(NOT_FOUND, "No students are linked to this account.")
        if len(ids) == 1:
            return ds.students[ids[0]]
        options = ", ".join(f"{i} ({ds.students[i]['name']})" for i in ids)
        raise ToolError(NEEDS_CLARIFICATION, f"Which student do you mean? Options: {options}.")
    return require_student_access(ds, caller, student_id)


def can_see_faq(caller: Caller, faq: dict) -> bool:
    """'all' FAQs are public; 'internal' ones are for coaches only; anything else fails closed."""
    audience = faq.get("audience", "all")
    if audience == "all":
        return True
    if audience == "internal":
        return caller.role == "coach"
    return False
