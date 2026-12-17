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


def test_anthropic_adapter_round_trip():
    from aboard.providers.anthropic import AnthropicAdapter

    captured = {}

    def transport(url, headers, payload):
        captured.update(url=url, headers=headers, payload=payload)
        return {
            "stop_reason": "tool_use",
            "content": [
                {"type": "text", "text": "Checking."},
                {"type": "tool_use", "id": "toolu_1",
                 "name": "calendar_list_today", "input": {"days": 1}},
            ],
            "usage": {"input_tokens": 10, "output_tokens": 5},
        }

    cfg = resolve_provider({"ABOARD_PROVIDER": "anthropic",
                            "ABOARD_MODEL": "claude-test",
                            "ANTHROPIC_API_KEY": "sk-ant-secret"})
    adapter = AnthropicAdapter(cfg, transport=transport)
    history = [
        Message("system", "You are Aboard."),
        Message("user", "today?"),
        Message("assistant", "", tool_calls=[
            ToolCall("toolu_0", "gmail.search", {"query": "invoice"})]),
        Message("tool", "{}", tool_call_id="toolu_0", name="gmail.search"),
        Message("tool", "{}", tool_call_id="toolu_0b", name="gmail.search"),
    ]
    result = adapter.chat(history, tools=TOOLS)
    assert captured["url"] == "https://api.anthropic.com/v1/messages"
    assert captured["headers"]["x-api-key"] == "sk-ant-secret"
    assert captured["headers"]["anthropic-version"] == "2023-06-01"
    payload = captured["payload"]
    assert payload["system"] == "You are Aboard."
    assert payload["max_tokens"] > 0
    assert payload["tools"][0]["name"] == "calendar_list_today"
    assert "input_schema" in payload["tools"][0]
    # Consecutive tool results merged into one user message.
    merged = payload["messages"][-1]
    assert merged["role"] == "user" and len(merged["content"]) == 2
    assert result.text == "Checking."
    assert result.tool_calls == [ToolCall(
        id="toolu_1", name="calendar.list_today", arguments={"days": 1})]


def test_get_adapter_dispatches_anthropic():
    from aboard.providers.anthropic import AnthropicAdapter
    from aboard.providers.openai_compatible import get_adapter

    adapter = get_adapter({"ABOARD_PROVIDER": "anthropic",
                           "ABOARD_MODEL": "claude-test",
                           "ANTHROPIC_API_KEY": "k"})
    assert isinstance(adapter, AnthropicAdapter)


def test_gemini_adapter_round_trip():
    from aboard.providers.gemini import GeminiAdapter

    captured = {}

    def transport(url, headers, payload):
        captured.update(url=url, headers=headers, payload=payload)
        return {
            "candidates": [{"finishReason": "STOP", "content": {
                "role": "model",
                "parts": [{"functionCall": {
                    "name": "calendar_list_today", "args": {"days": 1}}}]}}],
            "usageMetadata": {"totalTokenCount": 12},
        }

    cfg = resolve_provider({"ABOARD_PROVIDER": "gemini",
                            "ABOARD_MODEL": "gemini-test",
                            "GEMINI_API_KEY": "goog-secret"})
    adapter = GeminiAdapter(cfg, transport=transport)
    history = [
        Message("system", "You are Aboard."),
        Message("user", "today?"),
        Message("assistant", "", tool_calls=[
            ToolCall("x", "gmail.search", {"query": "invoice"})]),
        Message("tool", "{}", tool_call_id="x", name="gmail.search"),
    ]
    result = adapter.chat(history, tools=TOOLS)
    assert captured["url"].endswith("/models/gemini-test:generateContent")
    assert captured["headers"]["x-goog-api-key"] == "goog-secret"
    payload = captured["payload"]
    assert payload["systemInstruction"]["parts"][0]["text"] == "You are Aboard."
    decls = payload["tools"][0]["functionDeclarations"]
    assert decls[0]["name"] == "calendar_list_today"
    roles = [c["role"] for c in payload["contents"]]
    assert roles == ["user", "model", "user"]
    assert result.tool_calls[0].name == "calendar.list_today"
    assert result.tool_calls[0].arguments == {"days": 1}


def test_get_adapter_dispatches_gemini():
    from aboard.providers.gemini import GeminiAdapter
    from aboard.providers.openai_compatible import get_adapter

    adapter = get_adapter({"ABOARD_PROVIDER": "gemini",
                           "ABOARD_MODEL": "gemini-test",
                           "GEMINI_API_KEY": "k"})
    assert isinstance(adapter, GeminiAdapter)
