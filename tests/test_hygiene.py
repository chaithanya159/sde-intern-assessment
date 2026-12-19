"""Step 8: properties that must hold whatever is sent."""
import copy
import json
import random
from datetime import timedelta
from pathlib import Path

import pytest

from app.pipeline import run_tool
from app.policy import MAX_RESCHEDULES_PER_MONTH, in_winter_break, reschedules_this_month
from app.registry import TOOLS

APP_DIR = Path(__file__).resolve().parent.parent / "app"
CODES = {"forbidden", "not_found", "invalid_request", "needs_clarification"}


def test_the_code_never_reads_the_system_clock():
    banned = [".now(", ".today(", "utcnow", "time.time(", "perf_counter", "monotonic", "datetime.now", "date.today"]
    for path in APP_DIR.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for pattern in banned:
            assert pattern not in text, f"{path.name} uses {pattern}"


def test_read_tools_never_change_anything(store):
    d = store.data
    before = copy.deepcopy((d.sessions, d.tasks, d.feedback, d.reschedules, d.progress, d.faqs, d.roadmaps))
    for sid, role in [(s, "teen") for s in d.students] + [(p, "parent") for p in d.parents] + [(c, "coach") for c in d.coaches]:
        run_tool(store, "list_students", {"caller_id": sid, "role": role})
        run_tool(store, "search_faqs", {"caller_id": sid, "role": role, "args": {"query": "refund session"}})
        for student in d.students:
            for tool in ("get_roadmap", "list_sessions", "get_progress"):
                run_tool(store, tool, {"caller_id": sid, "role": role, "args": {"student_id": student}})
    assert copy.deepcopy((d.sessions, d.tasks, d.feedback, d.reschedules, d.progress, d.faqs, d.roadmaps)) == before
    assert store.log_path.read_text() == ""


def _scribble(value):
    if isinstance(value, dict):
        for k in list(value):
            _scribble(value[k])
            value[k] = "TAMPERED"
    elif isinstance(value, list):
        for item in value:
            _scribble(item)
        value.clear()


def test_changing_a_response_cannot_change_the_stored_data(store):
    calls = [("list_students", "C01", "coach", {}), ("get_roadmap", "P002", "parent", {"student_id": "ST002"}),
             ("list_sessions", "C01", "coach", {"student_id": "ST002"}), ("get_progress", "C01", "coach", {"student_id": "ST002"}),
             ("search_faqs", "C01", "coach", {"query": "refund"})]
    for tool, caller, role, args in calls:
        first = run_tool(store, tool, {"caller_id": caller, "role": role, "args": args})
        expected = copy.deepcopy(first)
        _scribble(first)
        assert run_tool(store, tool, {"caller_id": caller, "role": role, "args": args}) == expected, tool


def test_fuzz_always_answers_in_the_envelope_and_never_breaks_a_rule(store):
    rng = random.Random(11)
    junk = [None, True, False, 0, -1, 1.5, float("nan"), "", " ", [], {}, ["a"], {"a": 1}, "x" * 3000, "\ud800", "\x00",
            "\uff23", "9999-12-31T23:59:59-05:00", "2026-12-10", "S001' OR 1=1", "../../etc/passwd"]
    valid = {"student_id": ["ST001", "ST002", "st003", "ST005", "ST014"], "session_id": ["S001", "S005", "s010", "S044", "S067"],
             "new_datetime": ["2027-01-20T18:00:00+05:30", "2027-01-07T17:30:00+05:30", "2026-12-31T10:00:00+05:30",
                              "2026-12-21T20:00:00+05:30"],
             "name": ["sethi", "aarav"], "status": ["upcoming", "past"], "from": ["2026-11-01"], "to": ["2026-12-21"],
             "query": ["refund", "how long is a mentor session"], "reason": ["complaint", "mentor_change"],
             "summary": ["please call me"], "text": ["good session"]}
    callers = [("P001", "parent"), ("ST001", "teen"), ("C01", "coach"), ("P004", "parent"), ("C02", "coach"), ("P014", "parent"),
               ("P006", "parent"), ("P007", "parent")]

    d = store.data
    breaks_before = {s["session_id"] for s in d.sessions.values() if in_winter_break(s["start_dt"].date())}

    def overlaps():
        found = set()
        sessions = [s for s in d.sessions.values() if s["status"] == "scheduled"]
        for a in sessions:
            for b in sessions:
                if a["student_id"] == b["student_id"] and a["session_id"] < b["session_id"]:
                    if a["start_dt"] < b["start_dt"] + timedelta(minutes=b["duration_min"]) and \
                            b["start_dt"] < a["start_dt"] + timedelta(minutes=a["duration_min"]):
                        found.add((a["session_id"], b["session_id"]))
        return found

    overlaps_before = overlaps()
    tools = list(TOOLS)
    for _ in range(4000):
        tool = rng.choice(tools)
        props = list(TOOLS[tool].schema["properties"]) + (["bogus"] if rng.random() < .1 else [])
        args = {p: (rng.choice(junk) if rng.random() < .35 else rng.choice(valid.get(p, junk)))
                for p in props if rng.random() < .75}
        body = {}
        who = rng.choice(callers) if rng.random() < .8 else (rng.choice(junk), rng.choice(junk))
        if rng.random() < .97: body["caller_id"] = who[0]
        if rng.random() < .97: body["role"] = who[1]
        if rng.random() < .97: body["args"] = args

        result = run_tool(store, tool, body)                       # must not raise
        json.dumps(result, allow_nan=False)                        # must be strict JSON
        assert isinstance(result["ok"], bool)
        if result["ok"]:
            assert isinstance(result["data"], dict)
        else:
            assert result["error"]["code"] in CODES
            assert isinstance(result["error"]["message"], str) and 0 < len(result["error"]["message"]) < 2000

    # the fuzz really did exercise the actions...
    assert d.reschedules and d.tasks and d.feedback
    # ...and no rule was broken by any of it
    assert all(reschedules_this_month(d, sid) <= MAX_RESCHEDULES_PER_MONTH for sid in d.students)
    assert {s["session_id"] for s in d.sessions.values() if in_winter_break(s["start_dt"].date())} <= breaks_before
    assert overlaps() <= overlaps_before
    for r in d.reschedules:
        assert d.sessions[r["session_id"]]["status"] == "scheduled"
    assert len(store.log_path.read_text().splitlines()) == len(d.reschedules) + len(d.tasks) + len(d.feedback)
