"""Step 3: who may see which student. A privacy mistake here caps the whole grade."""
import pytest

from app.auth import (can_see_faq, identify_caller, require_session_access,
                      require_student_access, resolve_student, visible_students)
from app.errors import ToolError


def who(ds, caller_id, role):
    return identify_caller(ds, caller_id, role)


def code_of(fn, *args):
    with pytest.raises(ToolError) as exc:
        fn(*args)
    return exc.value.code


# ---- who the caller can act for
def test_teen_sees_only_self(ds):
    c = who(ds, "ST001", "teen")
    assert [s["student_id"] for s in visible_students(ds, c)] == ["ST001"]


def test_parent_with_two_children_sees_both(ds):
    c = who(ds, "P004", "parent")
    assert [s["student_id"] for s in visible_students(ds, c)] == ["ST005", "ST006"]


def test_both_parents_of_one_child_have_access(ds):
    for pid in ("P006", "P007"):
        assert require_student_access(ds, who(ds, pid, "parent"), "ST008")["student_id"] == "ST008"


def test_coach_sees_only_assigned_students(ds):
    c = who(ds, "C01", "coach")
    assert [s["student_id"] for s in visible_students(ds, c)] == ["ST001", "ST002", "ST005", "ST008", "ST012"]


def test_parent_ids_do_not_map_to_student_numbers(ds):
    # P005 is the parent of ST004 (not ST005); a naive id-matching shortcut would get this wrong.
    c = who(ds, "P005", "parent")
    assert c.student_ids == frozenset({"ST004"})


# ---- refusals
@pytest.mark.parametrize("caller,role,student", [
    ("P007", "parent", "ST012"),   # the example in the assignment brief: P007 is ST008's parent
    ("P001", "parent", "ST002"),   # another family
    ("ST001", "teen", "ST002"),    # teen reading another teen
    ("ST001", "teen", "ST008"),
    ("C01", "coach", "ST003"),     # coach reading another coach's student
    ("C02", "coach", "ST001"),
])
def test_cross_access_is_forbidden(ds, caller, role, student):
    assert code_of(require_student_access, ds, who(ds, caller, role), student) == "forbidden"


def test_forbidden_message_never_leaks_the_name(ds):
    with pytest.raises(ToolError) as exc:
        require_student_access(ds, who(ds, "P001", "parent"), "ST002")
    assert "Diya" not in exc.value.message and "Kapoor" not in exc.value.message


def test_unknown_student_is_not_found(ds):
    assert code_of(require_student_access, ds, who(ds, "P001", "parent"), "ST999") == "not_found"


def test_unknown_caller_is_forbidden(ds):
    assert code_of(identify_caller, ds, "P999", "parent") == "forbidden"


def test_role_must_match_the_account_type(ds):
    assert code_of(identify_caller, ds, "C01", "parent") == "forbidden"   # a coach id claiming to be a parent
    assert code_of(identify_caller, ds, "P001", "coach") == "forbidden"
    assert code_of(identify_caller, ds, "P001", "teen") == "forbidden"


@pytest.mark.parametrize("role", ["admin", "", None, 5])
def test_bad_role_is_invalid_request(ds, role):
    assert code_of(identify_caller, ds, "P001", role) == "invalid_request"


@pytest.mark.parametrize("bad", [None, "", "   ", 12, ["ST001"], {"id": "ST001"}])
def test_bad_student_id_type_is_invalid_request(ds, bad):
    assert code_of(require_student_access, ds, who(ds, "C01", "coach"), bad) == "invalid_request"


def test_lowercase_ids_are_accepted_but_never_widen_access(ds):
    c = who(ds, " st001 ", "teen")
    assert c.caller_id == "ST001"
    assert require_student_access(ds, c, "st001")["student_id"] == "ST001"
    assert code_of(require_student_access, ds, c, "st002") == "forbidden"


# ---- sessions are authorised through their student
def test_session_access_follows_the_student(ds):
    assert require_session_access(ds, who(ds, "P003", "parent"), "S010")["student_id"] == "ST003"
    assert code_of(require_session_access, ds, who(ds, "P001", "parent"), "S010") == "forbidden"
    assert code_of(require_session_access, ds, who(ds, "C01", "coach"), "S010") == "forbidden"


def test_session_forbidden_message_does_not_reveal_the_student(ds):
    with pytest.raises(ToolError) as exc:
        require_session_access(ds, who(ds, "P001", "parent"), "S010")
    assert "ST003" not in exc.value.message


def test_unknown_session_is_not_found(ds):
    assert code_of(require_session_access, ds, who(ds, "P001", "parent"), "S999") == "not_found"


# ---- omitted student_id is resolved only when there is exactly one possibility
def test_resolve_omitted_student(ds):
    assert resolve_student(ds, who(ds, "P001", "parent"))["student_id"] == "ST001"
    assert resolve_student(ds, who(ds, "ST004", "teen"))["student_id"] == "ST004"
    assert code_of(resolve_student, ds, who(ds, "P004", "parent")) == "needs_clarification"
    assert code_of(resolve_student, ds, who(ds, "C02", "coach")) == "needs_clarification"


def test_clarification_lists_only_the_callers_own_students(ds):
    with pytest.raises(ToolError) as exc:
        resolve_student(ds, who(ds, "P004", "parent"))
    assert "ST005" in exc.value.message and "ST006" in exc.value.message
    assert "ST001" not in exc.value.message


# ---- FAQ audiences
def test_internal_faqs_are_for_coaches_only(ds):
    internal = next(f for f in ds.faqs if f["faq_id"] == "F020")
    assert not can_see_faq(who(ds, "P001", "parent"), internal)
    assert not can_see_faq(who(ds, "ST001", "teen"), internal)
    assert can_see_faq(who(ds, "C01", "coach"), internal)


def test_unknown_audience_fails_closed(ds):
    assert not can_see_faq(who(ds, "C01", "coach"), {"audience": "founders"})
