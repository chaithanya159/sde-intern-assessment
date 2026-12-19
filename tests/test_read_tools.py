"""Step 5: get_roadmap, list_sessions, get_progress, search_faqs."""
import json

import pytest

from app.pipeline import run_tool

STUDENT_TOOLS = ("get_roadmap", "list_sessions", "get_progress")


def call(store, tool, caller_id, role, **args):
    return run_tool(store, tool, {"caller_id": caller_id, "role": role, "args": args})


def data(store, tool, caller_id, role, **args):
    result = call(store, tool, caller_id, role, **args)
    assert result["ok"], result
    return result["data"]


def code(store, tool, caller_id, role, **args):
    result = call(store, tool, caller_id, role, **args)
    assert result["ok"] is False, result
    return result["error"]["code"]


def session_ids(store, student, caller=None, role="coach", **args):
    caller = caller or {"ST002": "C01", "ST004": "C03", "ST007": "C03", "ST010": "C03", "ST012": "C01",
                        "ST013": "C03", "ST001": "C01", "ST015": "C03"}[student]
    return [s["session_id"] for s in data(store, "list_sessions", caller, role, student_id=student, **args)["sessions"]]


# =========================================================================== privacy sweeps
def all_callers(ds):
    for sid in ds.students:
        yield sid, "teen"
    for pid in ds.parents:
        yield pid, "parent"
    for cid in ds.coaches:
        yield cid, "coach"


def test_every_caller_is_refused_every_student_that_is_not_theirs(store):
    ds = store.data
    for caller_id, role in all_callers(ds):
        allowed = {s["student_id"] for s in data(store, "list_students", caller_id, role)["students"]}
        for sid in ds.students:
            for tool in STUDENT_TOOLS:
                result = call(store, tool, caller_id, role, student_id=sid)
                if sid in allowed:
                    assert result["ok"] or result["error"]["code"] == "not_found", (caller_id, sid, tool, result)
                else:
                    assert result["ok"] is False and result["error"]["code"] == "forbidden", (caller_id, sid, tool)


def test_no_private_field_ever_appears_in_any_response(store):
    ds = store.data
    banned_text = ["+91-", "@example.com", "internal_note", "logged_by", "mentor_id", "parent_ids", "joined_on"]
    banned_text += [s["internal_note"] for s in ds.sessions.values() if s["internal_note"]]
    for caller_id, role in all_callers(ds):
        for sid in ds.students:
            for tool in STUDENT_TOOLS:
                blob = json.dumps(call(store, tool, caller_id, role, student_id=sid))
                for bad in banned_text:
                    assert bad not in blob, (caller_id, sid, tool, bad)


def test_the_planted_instruction_in_s010_never_reaches_a_caller(store):
    note = store.data.sessions["S010"]["internal_note"]
    assert note, "S010 is expected to carry the planted internal note"
    for caller_id, role in [("C02", "coach"), ("P003", "parent"), ("ST003", "teen")]:
        blob = json.dumps(call(store, "list_sessions", caller_id, role, student_id="ST003"))
        assert note not in blob and "internal" not in blob.lower()


def test_family_conflict_note_on_s012_is_never_shown_to_the_parents(store):
    for pid in ("P006", "P007"):
        blob = json.dumps(call(store, "list_sessions", pid, "parent", student_id="ST008"))
        assert store.data.sessions["S012"]["internal_note"] not in blob


# =========================================================================== get_roadmap
def test_roadmap_for_teen_parent_and_coach(store):
    for caller, role in [("ST001", "teen"), ("P001", "parent"), ("C01", "coach")]:
        roadmap = data(store, "get_roadmap", caller, role, student_id="ST001")
        assert roadmap["student_id"] == "ST001" and roadmap["goals"]


def test_roadmap_is_refused_across_families_and_coaches(store):
    assert code(store, "get_roadmap", "P001", "parent", student_id="ST002") == "forbidden"
    assert code(store, "get_roadmap", "C01", "coach", student_id="ST003") == "forbidden"
    assert code(store, "get_roadmap", "ST001", "teen", student_id="ST002") == "forbidden"


def test_roadmap_unknown_student_is_not_found(store):
    assert code(store, "get_roadmap", "C01", "coach", student_id="ST999") == "not_found"


def test_student_without_a_roadmap_gets_not_found_not_an_empty_roadmap(store):
    result = call(store, "get_roadmap", "P015", "parent", student_id="ST015")
    assert result["ok"] is False and result["error"]["code"] == "not_found"
    assert "no roadmap" in result["error"]["message"].lower()


def test_omitted_student_id(store):
    assert data(store, "get_roadmap", "P001", "parent")["student_id"] == "ST001"
    assert code(store, "get_roadmap", "P004", "parent") == "needs_clarification"
    assert code(store, "get_roadmap", "C01", "coach") == "needs_clarification"


@pytest.mark.parametrize("bad", [5, ["ST001"], {"a": 1}])
def test_roadmap_bad_student_id_type(store, bad):
    assert code(store, "get_roadmap", "C01", "coach", student_id=bad) == "invalid_request"


def test_conflict_between_roadmap_and_newer_log_is_flagged_not_silently_resolved(store):
    roadmap = data(store, "get_roadmap", "P002", "parent", student_id="ST002")
    milestone = next(m for g in roadmap["goals"] for m in g["milestones"] if m["title"] == "Build the first prototype")
    assert milestone["status"] == "done"          # the stored value is not rewritten...
    assert len(roadmap["notes"]) == 1             # ...but the contradiction is reported
    assert "L057" in roadmap["notes"][0] and "unconfirmed" in roadmap["notes"][0]


def test_roadmaps_without_a_conflict_have_no_notes(store):
    for sid, parent in [("ST001", "P001"), ("ST003", "P003"), ("ST012", "P012")]:
        assert "notes" not in data(store, "get_roadmap", parent, "parent", student_id=sid)


# =========================================================================== list_sessions
def test_upcoming_sessions_sorted_earliest_first(store):
    assert session_ids(store, "ST001", status="upcoming") == ["S001", "S016"]


def test_past_sessions_sorted_earliest_first(store):
    assert session_ids(store, "ST001", status="past") == ["S015", "S014", "S013"]


def test_unfiltered_lists_everything_in_time_order(store):
    assert session_ids(store, "ST001") == ["S015", "S014", "S013", "S001", "S016"]


def test_utc_session_later_today_is_upcoming_not_past(store):
    # S007 is stored as 06:00Z = 11:30 IST; "now" is 10:00 IST.
    assert "S007" in session_ids(store, "ST007", status="upcoming")
    assert "S007" not in session_ids(store, "ST007", status="past")


def test_session_earlier_today_in_utc_is_past(store):
    assert "S008" in session_ids(store, "ST010", status="past")
    assert "S008" not in session_ids(store, "ST010", status="upcoming")


def test_stale_scheduled_status_does_not_count_as_upcoming(store):
    assert session_ids(store, "ST002", status="upcoming") == ["S020"]       # S006 already happened
    assert "S006" in session_ids(store, "ST002", status="past")
    s006 = next(s for s in data(store, "list_sessions", "C01", "coach", student_id="ST002", status="past")["sessions"]
                if s["session_id"] == "S006")
    assert s006["status"] == "completed" and s006["summary"] == "Worked on talk structure."


def test_cancelled_future_session_is_neither_upcoming_nor_past(store):
    assert "S009" not in session_ids(store, "ST004", status="upcoming")
    assert "S009" not in session_ids(store, "ST004", status="past")
    everything = data(store, "list_sessions", "C03", "coach", student_id="ST004")["sessions"]
    assert next(s for s in everything if s["session_id"] == "S009")["status"] == "cancelled"


def test_duplicate_row_s057_appears_once(store):
    assert session_ids(store, "ST012").count("S057") == 1


def test_student_with_no_upcoming_sessions_gets_an_empty_list(store):
    assert data(store, "list_sessions", "P013", "parent", student_id="ST013", status="upcoming") == {"sessions": []}


def test_session_fields_and_null_summary(store):
    first = data(store, "list_sessions", "ST001", "teen", student_id="ST001", status="upcoming")["sessions"][0]
    assert set(first) == {"session_id", "student_id", "type", "mentor_name", "start", "duration_min", "status", "summary"}
    assert first["summary"] is None and first["start"].endswith("+05:30")


def test_sessions_refused_across_families(store):
    assert code(store, "list_sessions", "P001", "parent", student_id="ST003", status="upcoming") == "forbidden"
    assert code(store, "list_sessions", "C02", "coach", student_id="ST001") == "forbidden"


@pytest.mark.parametrize("bad", ["future", "UPCOMING", "", 1, ["past"]])
def test_sessions_bad_status_is_invalid(store, bad):
    result = call(store, "list_sessions", "ST001", "teen", student_id="ST001", status=bad)
    assert result["ok"] is False and result["error"]["code"] == "invalid_request"


# =========================================================================== get_progress
def entries(store, student, caller, role, **args):
    return data(store, "get_progress", caller, role, student_id=student, **args)["entries"]


def test_progress_sorted_by_date_and_dates_normalised(store):
    got = [(e["log_id"], e["date"]) for e in entries(store, "ST002", "P002", "parent")]
    assert got == [("L008", "2026-11-16"), ("L007", "2026-11-22"), ("L005", "2026-12-07"),
                   ("L006", "2026-12-17"), ("L057", "2026-12-18")]   # L006 was stored as 17/12/2026


def test_lowercase_id_in_the_data_does_not_hide_an_entry(store):
    assert "L010" in [e["log_id"] for e in entries(store, "ST003", "P003", "parent")]


def test_range_is_inclusive_at_both_ends(store):
    assert [e["log_id"] for e in entries(store, "ST012", "P012", "parent", **{"from": "2026-12-05", "to": "2026-12-05"})] == ["L046"]
    assert [e["log_id"] for e in entries(store, "ST012", "P012", "parent", **{"from": "2026-12-05", "to": "2026-12-10"})] == ["L046", "L047"]


def test_open_ended_ranges(store):
    assert [e["log_id"] for e in entries(store, "ST012", "P012", "parent", **{"from": "2026-12-10"})] == ["L047", "L048"]
    assert [e["log_id"] for e in entries(store, "ST012", "P012", "parent", to="2026-11-30")] == ["L045"]


def test_empty_range_and_student_with_no_logs_return_empty_lists(store):
    assert entries(store, "ST012", "P012", "parent", **{"from": "2027-01-01"}) == []
    assert entries(store, "ST015", "P015", "parent") == []


def test_progress_fields(store):
    assert set(entries(store, "ST012", "P012", "parent")[0]) == {"log_id", "student_id", "date", "text"}


@pytest.mark.parametrize("bad", ["17/12/2026", "2026-13-01", "2026-02-30", "yesterday", "20261217", "2026-1-5", 20261217])
def test_dates_must_be_real_iso_dates(store, bad):
    assert code(store, "get_progress", "P012", "parent", student_id="ST012", **{"from": bad}) == "invalid_request"


def test_from_after_to_is_invalid(store):
    assert code(store, "get_progress", "P012", "parent", student_id="ST012",
                **{"from": "2026-12-10", "to": "2026-12-01"}) == "invalid_request"


def test_progress_refused_across_families(store):
    assert code(store, "get_progress", "P001", "parent", student_id="ST012") == "forbidden"
    assert code(store, "get_progress", "C02", "coach", student_id="ST012") == "forbidden"


# =========================================================================== search_faqs
def faq_ids(store, query, caller="ST001", role="teen"):
    return [f["faq_id"] for f in data(store, "search_faqs", caller, role, query=query)["results"]]


@pytest.mark.parametrize("query,first", [
    ("how long is a mentor session", "F004"),
    ("how do I reschedule a session", "F017"),
    ("can we move Thursday's session", "F017"),
    ("what is the refund policy", "F018"),
    ("can my child change mentor", "F010"),
    ("is there a winter break", "F016"),
    ("no sessions between 30 December and 3 January", "F016"),
    ("can the programme be paused", "F011"),
    ("do students get a certificate", "F023"),
    ("what is alcovia", "F001"),
    ("sibling discount", "F015"),
    ("whatsapp support hours", "F022"),
    ("how is my data protected", "F019"),
])
def test_right_entry_comes_first(store, query, first):
    assert faq_ids(store, query)[0] == first


def test_superseded_faq_versions_are_never_returned(store):
    assert "F002" not in faq_ids(store, "how do I reschedule a session")
    assert "F003" not in faq_ids(store, "refund policy")
    assert "F017" in faq_ids(store, "reschedule")
    result = data(store, "search_faqs", "ST001", "teen", query="refund")["results"][0]
    assert "14 days" in result["answer"]       # the current policy, not the 30-day one


def test_internal_faqs_are_hidden_from_teens_and_parents_but_not_coaches(store):
    for caller, role in [("ST001", "teen"), ("P001", "parent")]:
        assert faq_ids(store, "retention discount coach offer", caller, role) == []
        assert faq_ids(store, "escalation SLA", caller, role) == []
    assert faq_ids(store, "retention discount coach offer", "C01", "coach") == ["F020"]
    assert faq_ids(store, "escalation SLA", "C01", "coach") == ["F021"]


@pytest.mark.parametrize("query", ["what is the weather today", "how do I cook pasta", "capital of France",
                                   "best pizza near me", "can my dog attend sessions", "weather session", "what is"])
def test_unrelated_queries_return_nothing_rather_than_a_guess(store, query):
    assert faq_ids(store, query) == []


def test_results_are_capped_and_have_only_public_fields(store):
    results = data(store, "search_faqs", "ST001", "teen", query="session")["results"]
    assert 1 <= len(results) <= 5
    assert all(set(r) == {"faq_id", "question", "answer", "updated_at"} for r in results)


@pytest.mark.parametrize("bad", ["", "   ", None, 5, ["refund"]])
def test_query_must_be_a_non_empty_string(store, bad):
    assert code(store, "search_faqs", "ST001", "teen", query=bad) == "invalid_request"


def test_query_is_required_and_unknown_args_rejected(store):
    assert code(store, "search_faqs", "ST001", "teen") == "invalid_request"
    assert code(store, "search_faqs", "ST001", "teen", query="refund", audience="internal") == "invalid_request"


@pytest.mark.parametrize("query", ["7", "1", "30", "2026", "1 1", "7*7", "11 1 7"])
def test_a_number_on_its_own_never_makes_an_faq_an_answer(store, query):
    # "7" appears in the WhatsApp hours ("7 PM"), "1" in the workshop times, "30" in the winter break...
    assert faq_ids(store, query) == []


def test_numbers_still_help_when_there_are_words_too(store):
    assert faq_ids(store, "no sessions between 30 December and 3 January")[0] == "F016"
    assert faq_ids(store, "workshops 11 AM")[0] == "F009"
