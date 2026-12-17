"""OpenAI-compatible chat adapter (v0.4, issue #18).

One implementation for OpenAI, DeepSeek, Qwen, OpenRouter, Groq, and
local Ollama — they all speak POST {base_url}/chat/completions with
tool calling. Stdlib HTTPS only, no new dependencies. The transport is
injectable so tests use a fake, same pattern as the Telegram client.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Callable

from aboard.providers.base import (
    Completion, Message, ProviderError, ResolvedProvider, ToolCall,
    ToolNameMap,
)

# transport(url, headers, payload_dict) -> response_dict
Transport = Callable[[str, dict, dict], dict]


def _urllib_transport(url: str, headers: dict, payload: dict) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={**headers, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            body = json.loads(exc.read().decode())
            detail = (body.get("error") or {}).get("message") or ""
        except Exception:
            pass
        # Status + provider message only; never the key or payload.
        raise ProviderError(
            f"Provider returned HTTP {exc.code}"
            + (f": {detail}" if detail else "")) from None
    except urllib.error.URLError as exc:
        raise ProviderError(f"Cannot reach provider: {exc.reason}") from None


class OpenAICompatibleAdapter:
    def __init__(self, config: ResolvedProvider,
                 transport: Transport | None = None):
        self.config = config
        self.transport = transport or _urllib_transport

    def chat(self, messages: list[Message],
             tools: list[dict] | None = None) -> Completion:
        """One non-streaming completion. `tools` are neutral schemas
        from core.tools.tool_schemas()."""
        if not self.config.model:
            raise ProviderError("ABOARD_MODEL is not set")
        if self.config.key_required and not self.config.api_key:
            raise ProviderError(f"{self.config.key_env} is not set")
        names = ToolNameMap(t["name"] for t in tools or [])
        payload: dict = {
            "model": self.config.model,
            "messages": [self._wire_message(m, names) for m in messages],
        }
        if tools:
            payload["tools"] = [{
                "type": "function",
                "function": {
                    "name": names.to_wire[t["name"]],
                    "description": t["description"],
                    "parameters": t["parameters"],
                },
            } for t in tools]
        headers = {}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        data = self.transport(
            f"{self.config.base_url}/chat/completions", headers, payload)
        return self._parse(data, names)

    @staticmethod
    def _wire_message(message: Message, names: ToolNameMap) -> dict:
        wire: dict = {"role": message.role, "content": message.content}
        if message.role == "assistant" and message.tool_calls:
            wire["tool_calls"] = [{
                "id": call.id,
                "type": "function",
                "function": {
                    "name": names.to_wire.get(call.name, call.name),
                    "arguments": json.dumps(call.arguments),
                },
            } for call in message.tool_calls]
        if message.role == "tool":
            wire["tool_call_id"] = message.tool_call_id
        return wire

    @staticmethod
    def _parse(data: dict, names: ToolNameMap) -> Completion:
        choices = data.get("choices") or []
        if not choices:
            raise ProviderError("Provider returned no choices")
        choice = choices[0]
        message = choice.get("message") or {}
        tool_calls = []
        for raw in message.get("tool_calls") or []:
            function = raw.get("function") or {}
            try:
                arguments = json.loads(function.get("arguments") or "{}")
            except json.JSONDecodeError:
                arguments = {}
            if not isinstance(arguments, dict):
                arguments = {}
            tool_calls.append(ToolCall(
                id=raw.get("id") or "",
                name=names.public(function.get("name") or ""),
                arguments=arguments,
            ))
        return Completion(
            text=message.get("content") or "",
            tool_calls=tool_calls,
            finish_reason=choice.get("finish_reason"),
            usage=data.get("usage") or {},
        )


def get_adapter(env: dict | None = None,
                transport: Transport | None = None):
    """Adapter for the configured provider, or None if unconfigured."""
    from aboard.providers.base import resolve_provider

    config = resolve_provider(env)
    if config is None:
        return None
    if config.name == "anthropic":
        from aboard.providers.anthropic import AnthropicAdapter

        return AnthropicAdapter(config, transport=transport)
    if config.name == "gemini":
        from aboard.providers.gemini import GeminiAdapter

        return GeminiAdapter(config, transport=transport)
    return OpenAICompatibleAdapter(config, transport=transport)
