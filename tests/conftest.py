import pytest
from fastapi.testclient import TestClient

from app.data_store import Store
from app.main import app


@pytest.fixture
def store(tmp_path):
    # fresh data AND a private action log per test, so nothing leaks between tests
    return Store(log_path=tmp_path / "actions_log.jsonl")


@pytest.fixture
def ds(store):
    return store.data


@pytest.fixture
def client(store, monkeypatch):
    monkeypatch.setattr("app.main.get_store", lambda: store)
    return TestClient(app)
