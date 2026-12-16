"""Dashboard chat API (issue #21)."""
import pytest
from fastapi.testclient import TestClient

from aboard.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ABOARD_HOME", str(tmp_path))
    monkeypatch.delenv("ABOARD_PROVIDER", raising=False)
    return TestClient(app)


def test_chat_turn_history_reset(client):
    response = client.post("/api/chat", json={"message": "hello"})
    assert response.status_code == 200
    assert "ABOARD_PROVIDER" in response.json()["reply"]
    history = client.get("/api/chat/history").json()["messages"]
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert client.post("/api/chat/reset").status_code == 200
    assert client.get("/api/chat/history").json()["messages"] == []


def test_chat_requires_message(client):
    assert client.post("/api/chat", json={}).status_code == 422
    assert client.post("/api/chat", json={"message": "  "}).status_code == 422


def test_memory_api_round_trip(client):
    assert client.get("/api/memory").json()["facts"] == []
    response = client.post("/api/memory", json={"text": "Prefers tea"})
    assert response.status_code == 200
    facts = client.get("/api/memory").json()["facts"]
    assert facts[0]["text"] == "Prefers tea"
    assert client.request(
        "DELETE", "/api/memory", json={"selector": "1"}).status_code == 200
    assert client.get("/api/memory").json()["facts"] == []
    assert client.post("/api/memory", json={"text": ""}).status_code == 422
