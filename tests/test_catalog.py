"""Step 7: GET /tools describes the tools truthfully, and POST /reset puts everything back."""
import json
import re
from pathlib import Path

import pytest

from app.catalog import ORDER, error_codes
from app.registry import TOOLS
from app.validation import validate_args

SAMPLES = json.loads((Path(__file__).resolve().parent.parent / "data" / "sample_calls.json").read_text())


@pytest.fixture
def catalog(client):
    r = client.get("/tools")
    assert r.status_code == 200
    return r.json()


def by_name(catalog):
    return {t["name"]: t for t in catalog}


# ============================================================================ GET /tools
def test_lists_exactly_the_eight_tools_in_the_briefs_order(catalog):
    assert [t["name"] for t in catalog] == list(ORDER) and len(catalog) == 8


def test_every_entry_has_name_description_and_schema(catalog):
    for tool in catalog:
        assert isinstance(tool["name"], str) and re.fullmatch(r"[a-z_]+", tool["name"])
        assert len(tool["description"]) >= 150, tool["name"]
        assert tool["input_schema"] == tool["parameters"] == TOOLS[tool["name"]].schema


def test_schemas_are_well_formed(catalog):
    for tool in catalog:
        schema = tool["input_schema"]
        assert schema["type"] == "object" and schema["additionalProperties"] is False
        assert set(schema.get("required", [])) <= set(schema["properties"])
        for name, spec in schema["properties"].items():
            assert spec["type"] == "string", (tool["name"], name)
            assert len(spec["description"]) > 10, (tool["name"], name)
    assert by_name(catalog)["list_sessions"]["input_schema"]["properties"]["status"]["enum"] == ["upcoming", "past"]


def test_required_arguments_match_the_brief(catalog):
    required = {t["name"]: set(t["input_schema"].get("required", [])) for t in catalog}
    assert required["reschedule_session"] == {"session_id", "new_datetime"}
    assert required["search_faqs"] == {"query"}
    assert required["escalate_to_coach"] == {"reason", "summary"}
    assert required["log_feedback"] == {"text"}
    assert required["list_students"] == required["get_roadmap"] == set()


def test_progress_schema_uses_the_briefs_argument_names(catalog):
    assert set(by_name(catalog)["get_progress"]["input_schema"]["properties"]) == {"student_id", "from", "to"}


def test_every_sample_request_is_accepted_by_the_published_schema(catalog):
    schemas = {t["name"]: t["input_schema"] for t in catalog}
    for sample in SAMPLES:
        assert validate_args(schemas[sample["tool"]], sample["request"]["args"]) == sample["request"]["args"]


def test_descriptions_only_mention_tools_that_exist(catalog):
    for tool in catalog:
        for mentioned in re.findall(r"\b(?:list|get|search|reschedule|escalate|log)_[a-z_]+\b", tool["description"]):
            assert mentioned in TOOLS, (tool["name"], mentioned)


def test_error_guidance_matches_what_each_tool_can_return(catalog):
    desc = {t["name"]: t["description"] for t in catalog}
    assert "needs_clarification" not in desc["list_students"] and "forbidden" not in desc["search_faqs"]
    assert "needs_clarification" not in desc["reschedule_session"]      # it has no student_id argument
    assert "forbidden" in desc["reschedule_session"] and "not_found" in desc["reschedule_session"]
    for name in ("get_roadmap", "list_sessions", "get_progress", "escalate_to_coach", "log_feedback"):
        assert "needs_clarification" in desc[name], name
    assert all("invalid_request" in d for d in desc.values())


def test_error_guidance_is_derived_so_a_new_tool_gets_it_for_free():
    assert error_codes(TOOLS["reschedule_session"]) == ["forbidden", "not_found", "invalid_request"]
    assert error_codes(TOOLS["search_faqs"]) == ["invalid_request"]


def test_descriptions_say_when_to_use_each_action_and_what_not_to_claim(catalog):
    desc = {t["name"]: t["description"] for t in catalog}
    assert "session_id from list_sessions" in desc["reschedule_session"]
    assert "not that it is solved" in desc["escalate_to_coach"]
    assert "escalate_to_coach" in desc["log_feedback"] and "log_feedback" in desc["escalate_to_coach"]
    assert "never guess" in desc["list_students"].lower()


def test_the_catalog_needs_no_caller_and_exposes_no_data(client, catalog):
    blob = json.dumps(catalog)
    for private in ("+91-", "@example.com", "Ishaan", "Verma", "internal_note"):
        assert private not in blob


# ============================================================================ POST /reset
def post(client, tool, caller_id, role, **args):
    return client.post(f"/tools/{tool}", json={"caller_id": caller_id, "role": role, "args": args}).json()


def test_reset_undoes_actions_clears_the_log_and_restarts_numbering(client, store):
    assert post(client, "reschedule_session", "P001", "parent", session_id="S001",
                new_datetime="2027-01-20T18:00:00+05:30")["ok"]
    assert post(client, "escalate_to_coach", "P009", "parent", student_id="ST009", reason="complaint", summary="x")["ok"]
    assert post(client, "log_feedback", "ST010", "teen", student_id="ST010", text="hello")["ok"]
    assert len(store.log_path.read_text().splitlines()) == 3

    r = client.post("/reset")
    assert r.status_code == 200 and r.json()["ok"] is True

    assert store.log_path.read_text() == ""
    sessions = post(client, "list_sessions", "P001", "parent", student_id="ST001", status="upcoming")["data"]["sessions"]
    assert (sessions[0]["session_id"], sessions[0]["start"]) == ("S001", "2026-12-22T18:00:00+05:30")
    assert post(client, "escalate_to_coach", "P009", "parent", student_id="ST009", reason="complaint",
                summary="x")["data"]["task"]["task_id"] == "T-0001"
    assert post(client, "log_feedback", "ST010", "teen", student_id="ST010", text="hello")["data"]["feedback"]["feedback_id"] == "FB-0001"


def test_reset_restores_the_monthly_reschedule_allowance(client):
    def move(day):
        return post(client, "reschedule_session", "P014", "parent", session_id="S005",
                    new_datetime=f"2027-01-{day:02d}T17:30:00+05:30")
    assert all(move(d)["ok"] for d in (6, 7, 8)) and not move(9)["ok"]
    client.post("/reset")
    assert all(move(d)["ok"] for d in (6, 7, 8))


def test_reset_needs_no_body_and_can_be_called_repeatedly(client):
    assert client.post("/reset").json()["ok"] and client.post("/reset").json()["ok"]
    assert client.post("/reset", json={}).json()["ok"]


def test_reset_is_post_only(client):
    assert client.get("/reset").status_code == 405
