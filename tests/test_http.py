"""The real HTTP surface (FastAPI), including malformed requests and crashes."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.registry import TOOLS, Tool


def post(client, tool, **body):
    return client.post(f"/tools/{tool}", json=body)


def test_sample_call_over_http(client):
    r = post(client, "list_students", caller_id="P001", role="parent", args={})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "data": {"students": [
        {"student_id": "ST001", "name": "Ishaan Verma", "grade": 8, "coach_id": "C01", "status": "active"}]}}


def test_errors_are_in_the_body_with_http_200(client):
    r = post(client, "list_students", caller_id="P999", role="parent", args={})
    assert r.status_code == 200
    assert r.json()["error"]["code"] == "forbidden"


def test_malformed_json_gets_an_envelope_not_a_framework_error(client):
    r = client.post("/tools/list_students", content=b"{not json", headers={"content-type": "application/json"})
    assert r.status_code == 200
    assert r.json()["ok"] is False and r.json()["error"]["code"] == "invalid_request"


def test_empty_body_gets_an_envelope(client):
    r = client.post("/tools/list_students")
    assert r.json()["error"]["code"] == "invalid_request"


def test_unknown_tool_over_http(client):
    assert post(client, "nope", caller_id="P001", role="parent").json()["error"]["code"] == "not_found"


def test_a_crash_returns_500_without_leaking_details(client, monkeypatch):
    def boom(ctx, args):
        raise RuntimeError("secret internal detail")
    monkeypatch.setitem(TOOLS, "boom", Tool("boom", "x", {"type": "object", "properties": {}}, boom))
    r = post(client, "boom", caller_id="P001", role="parent", args={})
    assert r.status_code == 500
    assert r.json()["ok"] is False
    assert "secret" not in r.text
