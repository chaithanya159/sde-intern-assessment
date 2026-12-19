"""Contract test: every tool must reproduce the response shown in data/sample_calls.json.
Tools that are not built yet are skipped, so this file starts covering them automatically."""
import json
from pathlib import Path

import pytest

from app.pipeline import run_tool
from app.registry import TOOLS

SAMPLES = json.loads((Path(__file__).resolve().parent.parent / "data" / "sample_calls.json").read_text())


@pytest.mark.parametrize("sample", SAMPLES, ids=lambda s: s["tool"])
def test_matches_sample(sample, store):
    tool = sample["tool"]
    if tool not in TOOLS:
        pytest.skip("tool not built yet")
    got = run_tool(store, tool, sample["request"])
    want = sample["response"]
    assert got["ok"] is True, got

    if tool == "search_faqs":  # brief: only the first entry is checked
        assert got["data"]["results"][0] == want["data"]["results"][0]
    elif tool in ("escalate_to_coach", "log_feedback"):  # generated ids may differ
        key = "task" if tool == "escalate_to_coach" else "feedback"
        id_key = "task_id" if tool == "escalate_to_coach" else "feedback_id"
        got_item = dict(got["data"][key])
        assert isinstance(got_item.pop(id_key), str)
        want_item = dict(want["data"][key])
        want_item.pop(id_key)
        assert got_item == want_item
    else:
        assert got == want
