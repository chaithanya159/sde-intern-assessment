"""list_students: the first real tool, proving the whole pipeline end to end."""
import pytest

from app.pipeline import run_tool


def students(store, caller_id, role, args=None):
    result = run_tool(store, "list_students", {"caller_id": caller_id, "role": role, "args": args or {}})
    assert result["ok"], result
    return result["data"]["students"]


def ids(rows):
    return [r["student_id"] for r in rows]


def test_parent_gets_only_their_children(store):
    assert ids(students(store, "P004", "parent")) == ["ST005", "ST006"]
    assert ids(students(store, "P001", "parent")) == ["ST001"]


def test_teen_gets_only_themselves(store):
    assert ids(students(store, "ST011", "teen")) == ["ST011"]


def test_coach_gets_only_assigned_students(store):
    assert ids(students(store, "C03", "coach")) == ["ST004", "ST007", "ST010", "ST013", "ST015"]


def test_only_public_fields_are_returned(store):
    row = students(store, "P001", "parent")[0]
    assert set(row) == {"student_id", "name", "grade", "coach_id", "status"}  # no phone, parent_ids, joined_on


def test_name_filter_is_case_insensitive_and_matches_word_starts(store):
    assert ids(students(store, "P004", "parent", {"name": "KABIR"})) == ["ST005"]
    assert ids(students(store, "P004", "parent", {"name": "  kab  "})) == ["ST005"]
    assert ids(students(store, "P004", "parent", {"name": "Anaya Sethi"})) == ["ST006"]
    assert students(store, "P004", "parent", {"name": "bir"}) == []  # must be a word START, not any substring


def test_shared_surname_returns_both_children_so_the_model_must_ask(store):
    assert ids(students(store, "P004", "parent", {"name": "sethi"})) == ["ST005", "ST006"]


def test_two_aarav_are_both_listed_for_the_coach_who_sees_both(store):
    rows = students(store, "C02", "coach", {"name": "aarav"})
    assert ids(rows) == ["ST003", "ST011"]
    assert [r["name"] for r in rows] == ["Aarav Mehta", "Aarav Khanna"]  # ST011's stray space/lowercase is fixed


def test_name_filter_cannot_reach_outside_the_callers_students(store):
    assert students(store, "P001", "parent", {"name": "diya"}) == []        # Diya Kapoor is ST002's
    assert students(store, "ST001", "teen", {"name": "Aarav"}) == []
    assert students(store, "C01", "coach", {"name": "Aarav"}) == []         # both Aarav belong to coach C02


def test_blank_name_means_no_filter(store):
    assert ids(students(store, "P004", "parent", {"name": "   "})) == ["ST005", "ST006"]


def test_no_match_is_an_empty_list_not_an_error(store):
    assert students(store, "P004", "parent", {"name": "zzz"}) == []
