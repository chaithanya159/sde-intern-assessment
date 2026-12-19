"""Output allow-lists. A field that is not named here can never leave the service.

Tools build their responses ONLY through these functions, never by returning a stored
record directly. That is what keeps internal_note, phone numbers, emails, parent_ids,
mentor_id and logged_by out of every response.
"""
from __future__ import annotations


def public_student(student: dict) -> dict:
    return {
        "student_id": student["student_id"],
        "name": student["name"],
        "grade": student["grade"],
        "coach_id": student["coach_id"],
        "status": student["status"],
    }


def public_session(session: dict, status: str | None = None) -> dict:
    """internal_note and mentor_id are deliberately absent. `summary` is summary_for_family."""
    return {
        "session_id": session["session_id"],
        "student_id": session["student_id"],
        "type": session["type"],
        "mentor_name": session["mentor_name"],
        "start": session["start"],
        "duration_min": session["duration_min"],
        "status": status or session["status"],
        "summary": session["summary_for_family"],
    }


def public_roadmap(roadmap: dict) -> dict:
    return {
        "student_id": roadmap["student_id"],
        "updated_at": roadmap["updated_at"],
        "goals": [
            {
                "goal_id": goal["goal_id"],
                "title": goal["title"],
                "milestones": [
                    {
                        "milestone_id": m["milestone_id"],
                        "title": m["title"],
                        "status": m["status"],
                        "due_date": m["due_date"],
                    }
                    for m in goal["milestones"]
                ],
            }
            for goal in roadmap["goals"]
        ],
    }


def public_progress(entry: dict) -> dict:
    """logged_by is deliberately absent."""
    return {
        "log_id": entry["log_id"],
        "student_id": entry["student_id"],
        "date": entry["date"],
        "text": entry["text"],
    }


def public_faq(faq: dict) -> dict:
    """category and audience are deliberately absent."""
    return {
        "faq_id": faq["faq_id"],
        "question": faq["question"],
        "answer": faq["answer"],
        "updated_at": faq["updated_at"],
    }
