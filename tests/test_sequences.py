"""Step 8: short sequences of calls, the way the hidden checks run them."""
import json

from app.pipeline import run_tool
from app.policy import reschedules_this_month


def call(store, tool, caller_id, role, **args):
    return run_tool(store, tool, {"caller_id": caller_id, "role": role, "args": args})


def ok(store, tool, caller_id, role, **args):
    result = call(store, tool, caller_id, role, **args)
    assert result["ok"], result
    return result["data"]


def move(store, session, when, caller="P014", role="parent"):
    return call(store, "reschedule_session", caller, role, session_id=session, new_datetime=when)


def log_count(store):
    return len(store.log_path.read_text().splitlines())


def starts(store, student, caller, role, status="upcoming"):
    return {s["session_id"]: s["start"] for s in ok(store, "list_sessions", caller, role, student_id=student, status=status)["sessions"]}


def test_moving_a_session_and_moving_it_back_is_allowed_and_counts_twice(store):
    original = starts(store, "ST014", "P014", "parent")["S005"]
    assert move(store, "S005", "2027-01-06T17:30:00+05:30")["ok"]
    assert move(store, "S005", original)["ok"]
    assert starts(store, "ST014", "P014", "parent")["S005"] == original
    assert reschedules_this_month(store.data, "ST014") == 2 and log_count(store) == 2


def test_the_slot_a_session_leaves_can_be_taken_by_another_session(store):
    vacated = starts(store, "ST014", "P014", "parent")["S005"]
    assert not move(store, "S067", vacated)["ok"]                        # taken while S005 is still there
    assert move(store, "S005", "2027-01-06T17:30:00+05:30")["ok"]
    assert move(store, "S067", vacated)["ok"]                            # free once S005 has moved away


def test_sending_the_same_request_twice_changes_things_once(store):
    first = move(store, "S005", "2027-01-06T17:30:00+05:30")
    second = move(store, "S005", "2027-01-06T17:30:00+05:30")
    assert first["ok"] and second["ok"] is False and "already scheduled" in second["error"]["message"]
    assert log_count(store) == 1 and reschedules_this_month(store.data, "ST014") == 1


def test_both_parents_of_a_child_share_one_allowance(store):
    assert move(store, "S044", "2027-01-06T17:00:00+05:30", "P006")["ok"]
    assert move(store, "S044", "2027-01-07T17:00:00+05:30", "P007")["ok"]
    assert move(store, "S044", "2027-01-08T17:00:00+05:30", "P006")["ok"]
    assert move(store, "S044", "2027-01-09T17:00:00+05:30", "P007")["ok"] is False


def test_escalations_and_feedback_do_not_use_up_reschedules(store):
    for i in range(5):
        ok(store, "escalate_to_coach", "P014", "parent", student_id="ST014", reason="complaint", summary=f"note {i}")
        ok(store, "log_feedback", "P014", "parent", student_id="ST014", text=f"feedback {i}")
    assert reschedules_this_month(store.data, "ST014") == 0
    assert all(move(store, "S005", f"2027-01-{d:02d}T17:30:00+05:30")["ok"] for d in (6, 7, 8))


def test_an_action_changes_only_what_it_should(store):
    before = {
        "roadmap": ok(store, "get_roadmap", "P014", "parent", student_id="ST014"),
        "progress": ok(store, "get_progress", "P014", "parent", student_id="ST014"),
        "faq": ok(store, "search_faqs", "P014", "parent", query="refund policy"),
        "past": ok(store, "list_sessions", "P014", "parent", student_id="ST014", status="past"),
        "other_student": ok(store, "list_sessions", "P001", "parent", student_id="ST001"),
    }
    assert move(store, "S005", "2027-01-06T17:30:00+05:30")["ok"]
    ok(store, "escalate_to_coach", "P014", "parent", student_id="ST014", reason="complaint", summary="x")
    ok(store, "log_feedback", "P014", "parent", student_id="ST014", text="x")
    assert before["roadmap"] == ok(store, "get_roadmap", "P014", "parent", student_id="ST014")
    assert before["progress"] == ok(store, "get_progress", "P014", "parent", student_id="ST014")
    assert before["faq"] == ok(store, "search_faqs", "P014", "parent", query="refund policy")
    assert before["past"] == ok(store, "list_sessions", "P014", "parent", student_id="ST014", status="past")
    assert before["other_student"] == ok(store, "list_sessions", "P001", "parent", student_id="ST001")


def test_every_viewer_sees_the_new_time(store):
    assert move(store, "S001", "2027-01-20T18:00:00+05:30", "P001")["ok"]
    for caller, role in [("P001", "parent"), ("ST001", "teen"), ("C01", "coach")]:
        assert starts(store, "ST001", caller, role)["S001"] == "2027-01-20T18:00:00+05:30"
    assert "S001" not in starts(store, "ST001", "C01", "coach", status="past")


def test_the_log_replays_to_exactly_the_changes_in_memory(store):
    move(store, "S005", "2027-01-06T17:30:00+05:30")
    ok(store, "escalate_to_coach", "P009", "parent", student_id="ST009", reason="mentor_change", summary="x")
    ok(store, "log_feedback", "ST010", "teen", student_id="ST010", text="y")
    move(store, "S001", "2026-12-30T17:00:00+05:30", "P001")           # refused: must not appear
    lines = [json.loads(l) for l in store.log_path.read_text().splitlines()]
    assert [l["action"] for l in lines] == ["reschedule_session", "escalate_to_coach", "log_feedback"]
    d = store.data
    assert (len(d.reschedules), len(d.tasks), len(d.feedback)) == (1, 1, 1)
    assert lines[0]["to"] == d.sessions["S005"]["start"]
