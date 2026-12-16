"""Provider adapter core + OpenAI-compatible adapter (issue #18)."""
import pytest

from aboard.providers.base import (
    Message, ProviderError, ToolCall, ToolNameMap, resolve_provider,
    wire_name,
)
from aboard.providers.openai_compatible import OpenAICompatibleAdapter

TOOLS = [
    {"name": "calendar.list_today", "description": "today",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "gmail.send", "description": "send",
     "parameters": {"type": "object", "properties": {}}},
]


def test_wire_name_translation_and_collision():
    assert wire_name("calendar.list_today") == "calendar_list_today"
    names = ToolNameMap(["calendar.list_today", "gmail.send"])
    assert names.to_wire["gmail.send"] == "gmail_send"
    assert names.public("calendar_list_today") == "calendar.list_today"
    with pytest.raises(ProviderError):
        ToolNameMap(["a.b", "a_b"])


def test_resolve_provider_env():
    assert resolve_provider({}) is None
    cfg = resolve_provider({"ABOARD_PROVIDER": "deepseek",
                            "ABOARD_MODEL": "deepseek-chat",
                            "DEEPSEEK_API_KEY": "sk-test"})
    assert cfg.base_url == "https://api.deepseek.com/v1"
    assert cfg.configured and "sk-test" not in cfg.describe()
    ollama = resolve_provider({"ABOARD_PROVIDER": "ollama",
                               "ABOARD_MODEL": "llama3.1"})
    assert ollama.configured  # local: no key needed
    with pytest.raises(ProviderError):
        resolve_provider({"ABOARD_PROVIDER": "anthropic"})
    with pytest.raises(ProviderError):
        resolve_provider({"ABOARD_PROVIDER": "nope"})
    with pytest.raises(ProviderError):
        resolve_provider({"ABOARD_PROVIDER": "openai-compatible",
                          "ABOARD_MODEL": "m"})


def _adapter(response):
    captured = {}

    def transport(url, headers, payload):
        captured.update(url=url, headers=headers, payload=payload)
        return response

    cfg = resolve_provider({"ABOARD_PROVIDER": "openai",
                            "ABOARD_MODEL": "gpt-test",
                            "OPENAI_API_KEY": "sk-secret"})
    return OpenAICompatibleAdapter(cfg, transport=transport), captured


def test_chat_request_shape_and_tool_call_parse():
    adapter, captured = _adapter({
        "choices": [{"finish_reason": "tool_calls", "message": {
            "content": None,
            "tool_calls": [{"id": "call_1", "type": "function", "function": {
                "name": "calendar_list_today",
                "arguments": '{"days": 2}'}}]}}],
        "usage": {"total_tokens": 42},
    })
    result = adapter.chat([Message("user", "what's on?")], tools=TOOLS)
    assert captured["url"] == "https://api.openai.com/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer sk-secret"
    wire_tools = captured["payload"]["tools"]
    assert wire_tools[0]["function"]["name"] == "calendar_list_today"
    assert result.tool_calls == [
        ToolCall(id="call_1", name="calendar.list_today",
                 arguments={"days": 2})]
    assert result.usage["total_tokens"] == 42


def test_chat_round_trips_tool_result_message():
    adapter, captured = _adapter({
        "choices": [{"finish_reason": "stop",
                     "message": {"content": "You have standup at 9."}}]})
    history = [
        Message("user", "what's on?"),
        Message("assistant", "", tool_calls=[
            ToolCall("call_1", "calendar.list_today", {"days": 1})]),
        Message("tool", '{"events": []}', tool_call_id="call_1",
                name="calendar.list_today"),
    ]
    result = adapter.chat(history, tools=TOOLS)
    sent = captured["payload"]["messages"]
    assert sent[1]["tool_calls"][0]["function"]["name"] == "calendar_list_today"
    assert sent[2]["tool_call_id"] == "call_1"
    assert result.text == "You have standup at 9."


def test_chat_errors_never_leak_key():
    cfg = resolve_provider({"ABOARD_PROVIDER": "openai",
                            "ABOARD_MODEL": "gpt-test"})
    adapter = OpenAICompatibleAdapter(cfg, transport=lambda *a: {})
    with pytest.raises(ProviderError, match="OPENAI_API_KEY"):
        adapter.chat([Message("user", "hi")])
    adapter2, _ = _adapter({"choices": []})
    with pytest.raises(ProviderError, match="no choices"):
        adapter2.chat([Message("user", "hi")])
