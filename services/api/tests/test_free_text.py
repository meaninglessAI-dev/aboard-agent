"""Free-text Telegram + CLI wiring (issue #20)."""
import pytest
from typer.testing import CliRunner

from aboard.channels.core import IdentityStore, InboundMessage
from aboard.channels.router import build_router
from aboard.channels.telegram import TelegramClient, process_updates
from aboard.cli import app


@pytest.fixture
def paired(tmp_path, monkeypatch):
    monkeypatch.setenv("ABOARD_HOME", str(tmp_path))
    monkeypatch.delenv("ABOARD_PROVIDER", raising=False)
    identities = IdentityStore(db_path=tmp_path / "aboard.db")
    code = identities.create_pairing_code("telegram")
    identities.redeem_pairing_code("telegram", code, "42", "42", "Owner")
    return identities


def _update(text, sender="42", update_id=1):
    return {"update_id": update_id, "message": {
        "text": text, "from": {"id": int(sender), "first_name": "O"},
        "chat": {"id": int(sender), "type": "private"}}}


def _client(sent):
    def transport(method, payload):
        sent.append((method, payload))
        return {"ok": True, "result": True}
    return TelegramClient("token", transport=transport)


def test_free_text_runs_via_executor_with_typing(paired):
    sent, queued = [], []
    router = build_router()
    router.identities = paired
    process_updates([_update("what's on tomorrow?")], _client(sent),
                    router, executor=queued.append)
    assert len(queued) == 1 and sent == []  # nothing blocked/sent inline
    queued[0]()
    methods = [m for m, _ in sent]
    assert "sendChatAction" in methods
    reply = [p["text"] for m, p in sent if m == "sendMessage"][0]
    assert "ABOARD_PROVIDER" in reply  # no provider: setup instructions


def test_stranger_free_text_ignored_and_command_sync(paired):
    sent, queued = [], []
    router = build_router()
    router.identities = paired
    process_updates([_update("hello", sender="99"),
                     _update("/help", update_id=2)],
                    _client(sent), router, executor=queued.append)
    assert queued == []
    texts = [p["text"] for m, p in sent if m == "sendMessage"]
    assert len(texts) == 1 and "/today" in texts[0]


def test_new_command_resets(paired):
    router = build_router()
    router.identities = paired
    from aboard.core.agent import ConversationStore

    ConversationStore().append("telegram", "user", "old")
    reply = router.handle(InboundMessage(
        channel="telegram", sender_id="42", chat_id="42",
        text="/new", is_private=True))
    assert "Fresh conversation" in reply.text
    assert ConversationStore().history("telegram") == []


def test_cli_chat_one_shot_and_new(paired):
    result = CliRunner().invoke(app, ["chat", "hello"])
    assert result.exit_code == 0
    assert "ABOARD_PROVIDER" in result.output
    result = CliRunner().invoke(app, ["chat"], input="/new\nexit\n")
    assert "Fresh conversation" in result.output
