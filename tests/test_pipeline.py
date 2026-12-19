"""Step 4: every call goes through the same checks, in the same order, and answers in the same shape."""
import pytest

from app.errors import ERROR_CODES
from app.pipeline import run_tool
from app.validation import validate_args
from app.errors import ToolError


def call(store, tool="list_students", caller_id="P001", role="parent", args=None, **extra):
    body = {"caller_id": caller_id, "role": role, "args": {} if args is None else args}
    body.update(extra)
    return run_tool(store, tool, body)


def error_code(result):
    assert result["ok"] is False
    return result["error"]["code"]


# ---- envelope shape
def test_success_envelope_has_exactly_ok_and_data(store):
    result = call(store)
    assert set(result) == {"ok", "data"} and result["ok"] is True


def test_error_envelope_has_code_and_message_only(store):
    result = call(store, caller_id="P999")
    assert set(result) == {"ok", "error"}
    assert set(result["error"]) == {"code", "message"}
    assert result["error"]["code"] in ERROR_CODES
    assert isinstance(result["error"]["message"], str) and result["error"]["message"]


# ---- request body
@pytest.mark.parametrize("body", [None, [], "text", 5, True])
def test_body_must_be_an_object(store, body):
    assert error_code(run_tool(store, "list_students", body)) == "invalid_request"


def test_unknown_tool_is_not_found(store):
    result = run_tool(store, "drop_database", {"caller_id": "P001", "role": "parent", "args": {}})
    assert error_code(result) == "not_found"
    assert "list_students" in result["error"]["message"]  # tells the model what does exist


def test_missing_caller_or_role_is_invalid(store):
    assert error_code(run_tool(store, "list_students", {"role": "parent"})) == "invalid_request"
    assert error_code(run_tool(store, "list_students", {"caller_id": "P001"})) == "invalid_request"


def test_unknown_caller_is_forbidden(store):
    assert error_code(call(store, caller_id="P999")) == "forbidden"


def test_identity_is_checked_before_args(store):
    # an unrecognised caller must not even learn what the arguments should look like
    assert error_code(call(store, caller_id="P999", args={"bogus": 1})) == "forbidden"


# ---- args
def test_args_may_be_missing_or_null(store):
    assert call(store, args=None)["ok"]
    assert run_tool(store, "list_students", {"caller_id": "P001", "role": "parent"})["ok"]
    assert run_tool(store, "list_students", {"caller_id": "P001", "role": "parent", "args": None})["ok"]


@pytest.mark.parametrize("args", [[], "x", 5, ["name"]])
def test_args_must_be_an_object(store, args):
    assert error_code(call(store, args=args)) == "invalid_request"


def test_unknown_argument_is_rejected_not_ignored(store):
    result = call(store, args={"student_id": "ST002"})
    assert error_code(result) == "invalid_request"
    assert "student_id" in result["error"]["message"]


@pytest.mark.parametrize("value", [5, True, ["Kabir"], {"x": 1}])
def test_wrong_argument_type_is_rejected(store, value):
    assert error_code(call(store, args={"name": value})) == "invalid_request"


# ---- the validator on its own
SCHEMA = {"type": "object", "required": ["a"],
          "properties": {"a": {"type": "string"}, "b": {"type": "string", "enum": ["x", "y"]}, "n": {"type": "integer"}}}


def test_validator_required_enum_and_integer_rules():
    assert validate_args(SCHEMA, {"a": "1", "b": None}) == {"a": "1"}  # null optional is dropped
    for bad in [{}, {"a": None}, {"a": "1", "b": "z"}, {"a": "1", "n": True}, {"a": "1", "n": "5"}]:
        with pytest.raises(ToolError) as exc:
            validate_args(SCHEMA, bad)
        assert exc.value.code == "invalid_request"
