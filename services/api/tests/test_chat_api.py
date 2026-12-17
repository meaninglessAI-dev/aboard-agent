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


def test_webhook_not_configured_404(client, monkeypatch):
    monkeypatch.delenv("ABOARD_TELEGRAM_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("ABOARD_TELEGRAM_WEBHOOK_SECRET", raising=False)
    assert client.post("/api/telegram/webhook",
                       json={"update_id": 1}).status_code == 404


def test_webhook_secret_verified(client, monkeypatch):
    monkeypatch.setenv("ABOARD_TELEGRAM_WEBHOOK_URL",
                       "https://example.com/api/telegram/webhook")
    monkeypatch.setenv("ABOARD_TELEGRAM_WEBHOOK_SECRET", "s3cret")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "token")
    bad = client.post("/api/telegram/webhook", json={"update_id": 1},
                      headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"})
    assert bad.status_code == 403
    # Stranger message: routed, ignored, no Telegram call needed.
    ok = client.post(
        "/api/telegram/webhook",
        json={"update_id": 2, "message": {
            "text": "hello", "from": {"id": 99},
            "chat": {"id": 99, "type": "private"}}},
        headers={"X-Telegram-Bot-Api-Secret-Token": "s3cret"})
    assert ok.status_code == 200 and ok.json() == {"ok": True}
