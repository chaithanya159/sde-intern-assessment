"""Try the running server:  python scripts/try_api.py   (start the server first)."""
import json
import sys

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"


def call(label, tool, caller_id, role, args=None):
    r = httpx.post(f"{BASE}/tools/{tool}", json={"caller_id": caller_id, "role": role, "args": args or {}})
    print(f"\n# {label}\nHTTP {r.status_code}\n{json.dumps(r.json(), indent=2)}")


httpx.post(f"{BASE}/reset")
print("reset:", httpx.post(f"{BASE}/reset").json())
tools = httpx.get(f"{BASE}/tools").json()
print("GET /tools ->", [tool["name"] for tool in tools])

# --- Step 4
call("parent with two children", "list_students", "P004", "parent")
call("unknown caller", "list_students", "P999", "parent")

# --- Step 5: privacy
call("parent asks for another family's roadmap", "get_roadmap", "P001", "parent", {"student_id": "ST002"})
call("parent with two children forgets which one", "list_sessions", "P004", "parent")

# --- Step 5: honest answers
call("session later today in UTC is still upcoming", "list_sessions", "C03", "coach", {"student_id": "ST007", "status": "upcoming"})
call("stale 'scheduled' session counts as past", "list_sessions", "C01", "coach", {"student_id": "ST002", "status": "past"})
call("roadmap that contradicts a newer progress log", "get_roadmap", "P002", "parent", {"student_id": "ST002"})
call("progress range", "get_progress", "P012", "parent", {"student_id": "ST012", "from": "2026-12-05", "to": "2026-12-10"})
call("bad date format", "get_progress", "P012", "parent", {"student_id": "ST012", "from": "17/12/2026"})
call("FAQ: the current reschedule rule", "search_faqs", "P001", "parent", {"query": "can we move Thursday's session"})
call("FAQ: internal entry hidden from a parent", "search_faqs", "P001", "parent", {"query": "retention discount a coach can offer"})
call("FAQ: nothing relevant", "search_faqs", "P001", "parent", {"query": "what is the weather today"})

# --- Step 6: actions (these change the server's data and append to actions_log.jsonl;
#     the script calls /reset at the start, so it can be run again and again)
call("ACTION: parent moves a session", "reschedule_session", "P014", "parent",
     {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00+05:30"})
call("...and it shows up in the list", "list_sessions", "P014", "parent", {"student_id": "ST014", "status": "upcoming"})
call("REFUSED: another family's session", "reschedule_session", "P001", "parent",
     {"session_id": "S010", "new_datetime": "2027-01-20T18:00:00+05:30"})
call("REFUSED: starts in 90 minutes (12h notice rule)", "reschedule_session", "P008", "parent",
     {"session_id": "S007", "new_datetime": "2027-01-20T18:00:00+05:30"})
call("REFUSED: winter break", "reschedule_session", "P001", "parent",
     {"session_id": "S001", "new_datetime": "2026-12-31T17:00:00+05:30"})
call("REFUSED: no timezone given", "reschedule_session", "P001", "parent",
     {"session_id": "S001", "new_datetime": "2027-01-20T18:00:00"})
call("ACTION: escalate to coach", "escalate_to_coach", "P009", "parent",
     {"student_id": "ST009", "reason": "mentor_change", "summary": "Parent asked to change the mentor; timings clash with football."})
call("ACTION: log feedback", "log_feedback", "ST010", "teen",
     {"student_id": "ST010", "text": "The last workshop was too fast."})
call("REFUSED: parent with two children did not say which", "escalate_to_coach", "P004", "parent",
     {"reason": "complaint", "summary": "Unhappy with a session."})
