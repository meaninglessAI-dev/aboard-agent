"""Memory store + CLI (issue #24)."""
import pytest
from typer.testing import CliRunner

from aboard.cli import app
from aboard.core.memory import MemoryError, MemoryStore


@pytest.fixture
def store(tmp_path):
    return MemoryStore(path=tmp_path / "MEMORY.md")


def test_add_list_dedupe(store):
    store.add("Prefers morning briefings", today="2026-12-16")
    store.add("prefers morning briefings")  # dedupe, case-insensitive
    store.add("Allergic to peanuts", today="2026-12-16")
    facts = store.facts()
    assert [f.text for f in facts] == [
        "Prefers morning briefings", "Allergic to peanuts"]
    assert facts[0].date == "2026-12-16"
    assert "- (2026-12-16) Prefers" in store.path.read_text()


def test_owner_edits_preserved(store):
    store.path.write_text(
        "# My notes\n\nSome intro I wrote.\n\n## Facts\n"
        "- Hand-written fact\n\n## Other\n- not under facts but a bullet\n")
    store.add("New fact", today="2026-12-16")
    text = store.path.read_text()
    assert "Some intro I wrote." in text
    assert "Hand-written fact" in text and "New fact" in text


def test_forget_by_number_and_text(store):
    store.add("Alpha fact")
    store.add("Beta fact")
    assert store.forget("1").text == "Alpha fact"
    assert store.forget("beta").text == "Beta fact"
    assert store.facts() == []
    with pytest.raises(MemoryError):
        store.forget("nope")


def test_forget_ambiguous_and_too_long(store):
    store.add("Likes tea")
    store.add("Likes coffee")
    with pytest.raises(MemoryError, match="2 facts match"):
        store.forget("likes")
    with pytest.raises(MemoryError, match="too long"):
        store.add("x" * 501)


def test_cli_memory_round_trip(tmp_path, monkeypatch):
    monkeypatch.setenv("ABOARD_HOME", str(tmp_path))
    runner = CliRunner()
    assert "Nothing remembered" in runner.invoke(
        app, ["memory", "list"]).output
    assert "Remembered" in runner.invoke(
        app, ["memory", "add", "Lives in Shanghai"]).output
    assert "1." in runner.invoke(app, ["memory", "list"]).output
    assert "Forgotten" in runner.invoke(
        app, ["memory", "forget", "1"]).output
    assert str(tmp_path) in runner.invoke(app, ["memory", "path"]).output


def test_remember_forget_in_chat_no_provider(tmp_path, monkeypatch):
    monkeypatch.setenv("ABOARD_HOME", str(tmp_path))
    monkeypatch.delenv("ABOARD_PROVIDER", raising=False)
    from aboard.core.agent import run_turn
    from aboard.core.memory import MemoryStore

    reply = run_turn("telegram", "remember that I prefer tea")
    assert reply == "🧠 Remembered: I prefer tea"
    assert [f.text for f in MemoryStore().facts()] == ["I prefer tea"]
    reply = run_turn("cli", "Forget that I prefer tea.")
    assert "Forgotten" in reply
    assert MemoryStore().facts() == []
    reply = run_turn("cli", "forget that nothing")
    assert "No remembered fact" in reply


def test_memory_remember_tool(tmp_path, monkeypatch):
    monkeypatch.setenv("ABOARD_HOME", str(tmp_path))
    from aboard.core.memory import MemoryStore
    from aboard.core.tools import call_tool, tool_schemas

    assert "memory.remember" in [t["name"] for t in tool_schemas()]
    result = call_tool("memory.remember", {"fact": "Has a dog named Milo"})
    assert result["status"] == "remembered"
    assert MemoryStore().facts()[0].text == "Has a dog named Milo"
