"""Anthropic native adapter (v0.4, issue #22).

Second wire format over the same neutral types — proof the provider
abstraction holds. Messages API differences from OpenAI-compatible:
system prompt is a top-level field, tools use `input_schema`, tool
calls/results are content blocks, and `max_tokens` is required.
Stdlib HTTPS, injectable transport, key never logged or in errors.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Callable

from aboard.providers.base import (
    Completion, Message, ProviderError, ResolvedProvider, ToolCall,
    ToolNameMap,
)

Transport = Callable[[str, dict, dict], dict]
ANTHROPIC_VERSION = "2023-06-01"
DEFAULT_MAX_TOKENS = 4096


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
        raise ProviderError(
            f"Anthropic returned HTTP {exc.code}"
            + (f": {detail}" if detail else "")) from None
    except urllib.error.URLError as exc:
        raise ProviderError(f"Cannot reach Anthropic: {exc.reason}") from None


class AnthropicAdapter:
    def __init__(self, config: ResolvedProvider,
                 transport: Transport | None = None):
        self.config = config
        self.transport = transport or _urllib_transport

    def chat(self, messages: list[Message],
             tools: list[dict] | None = None) -> Completion:
        if not self.config.model:
            raise ProviderError("ABOARD_MODEL is not set")
        if not self.config.api_key:
            raise ProviderError(f"{self.config.key_env} is not set")
        names = ToolNameMap(t["name"] for t in tools or [])
        system = "\n\n".join(m.content for m in messages
                              if m.role == "system" and m.content)
        payload: dict = {
            "model": self.config.model,
            "max_tokens": int(os.environ.get("ABOARD_MAX_TOKENS")
                              or DEFAULT_MAX_TOKENS),
            "messages": self._wire_messages(messages, names),
        }
        if system:
            payload["system"] = system
        if tools:
            payload["tools"] = [{
                "name": names.to_wire[t["name"]],
                "description": t["description"],
                "input_schema": t["parameters"],
            } for t in tools]
        headers = {
            "x-api-key": self.config.api_key,
            "anthropic-version": ANTHROPIC_VERSION,
        }
        data = self.transport(
            f"{self.config.base_url}/messages", headers, payload)
        return self._parse(data, names)

    @staticmethod
    def _wire_messages(messages: list[Message],
                       names: ToolNameMap) -> list[dict]:
        wire: list[dict] = []
        for message in messages:
            if message.role == "system":
                continue
            if message.role == "tool":
                block = {"type": "tool_result",
                         "tool_use_id": message.tool_call_id,
                         "content": message.content}
                # Consecutive tool results merge into one user message,
                # which is what the Messages API expects.
                if wire and wire[-1]["role"] == "user" and isinstance(
                        wire[-1]["content"], list) and wire[-1]["content"] \
                        and wire[-1]["content"][0].get("type") == "tool_result":
                    wire[-1]["content"].append(block)
                else:
                    wire.append({"role": "user", "content": [block]})
                continue
            if message.role == "assistant" and message.tool_calls:
                content = []
                if message.content:
                    content.append({"type": "text", "text": message.content})
                content += [{
                    "type": "tool_use",
                    "id": call.id,
                    "name": names.to_wire.get(call.name, call.name),
                    "input": call.arguments,
                } for call in message.tool_calls]
                wire.append({"role": "assistant", "content": content})
                continue
            wire.append({"role": message.role, "content": message.content})
        return wire

    @staticmethod
    def _parse(data: dict, names: ToolNameMap) -> Completion:
        if data.get("type") == "error":
            detail = (data.get("error") or {}).get("message") or "unknown"
            raise ProviderError(f"Anthropic error: {detail}")
        text_parts, tool_calls = [], []
        for block in data.get("content") or []:
            if block.get("type") == "text":
                text_parts.append(block.get("text") or "")
            elif block.get("type") == "tool_use":
                arguments = block.get("input")
                tool_calls.append(ToolCall(
                    id=block.get("id") or "",
                    name=names.public(block.get("name") or ""),
                    arguments=arguments if isinstance(arguments, dict) else {},
                ))
        return Completion(
            text="".join(text_parts),
            tool_calls=tool_calls,
            finish_reason=data.get("stop_reason"),
            usage=data.get("usage") or {},
        )
