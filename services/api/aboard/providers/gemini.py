"""Gemini native adapter (v0.5 optional, issue #29).

Third wire format over the same neutral types, completing the native
trio. generateContent differences: model in the URL path, system
instruction separate, roles are user/model, tool calls and results
are functionCall/functionResponse parts, and there are no tool-call
ids (synthesised here). Stdlib HTTPS, injectable transport, key in
the x-goog-api-key header and never in errors.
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
        raise ProviderError(
            f"Gemini returned HTTP {exc.code}"
            + (f": {detail}" if detail else "")) from None
    except urllib.error.URLError as exc:
        raise ProviderError(f"Cannot reach Gemini: {exc.reason}") from None


class GeminiAdapter:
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
        payload: dict = {"contents": self._wire_contents(messages, names)}
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        if tools:
            payload["tools"] = [{"functionDeclarations": [{
                "name": names.to_wire[t["name"]],
                "description": t["description"],
                "parameters": t["parameters"],
            } for t in tools]}]
        headers = {"x-goog-api-key": self.config.api_key}
        url = (f"{self.config.base_url}/models/"
               f"{self.config.model}:generateContent")
        data = self.transport(url, headers, payload)
        return self._parse(data, names)

    @staticmethod
    def _wire_contents(messages: list[Message],
                       names: ToolNameMap) -> list[dict]:
        contents: list[dict] = []
        for message in messages:
            if message.role == "system":
                continue
            if message.role == "tool":
                part = {"functionResponse": {
                    "name": names.to_wire.get(message.name or "",
                                              message.name or ""),
                    "response": {"result": message.content},
                }}
                if contents and contents[-1]["role"] == "user" and \
                        "functionResponse" in contents[-1]["parts"][0]:
                    contents[-1]["parts"].append(part)
                else:
                    contents.append({"role": "user", "parts": [part]})
                continue
            if message.role == "assistant" and message.tool_calls:
                parts = []
                if message.content:
                    parts.append({"text": message.content})
                parts += [{"functionCall": {
                    "name": names.to_wire.get(call.name, call.name),
                    "args": call.arguments,
                }} for call in message.tool_calls]
                contents.append({"role": "model", "parts": parts})
                continue
            role = "model" if message.role == "assistant" else "user"
            contents.append({"role": role,
                             "parts": [{"text": message.content}]})
        return contents

    @staticmethod
    def _parse(data: dict, names: ToolNameMap) -> Completion:
        if data.get("error"):
            detail = (data["error"] or {}).get("message") or "unknown"
            raise ProviderError(f"Gemini error: {detail}")
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderError("Gemini returned no candidates")
        candidate = candidates[0]
        text_parts, tool_calls = [], []
        for index, part in enumerate(
                (candidate.get("content") or {}).get("parts") or []):
            if "text" in part:
                text_parts.append(part.get("text") or "")
            elif "functionCall" in part:
                call = part["functionCall"] or {}
                arguments = call.get("args")
                tool_calls.append(ToolCall(
                    id=f"gemini-{index}",
                    name=names.public(call.get("name") or ""),
                    arguments=arguments if isinstance(arguments, dict) else {},
                ))
        return Completion(
            text="".join(text_parts),
            tool_calls=tool_calls,
            finish_reason=candidate.get("finishReason"),
            usage=data.get("usageMetadata") or {},
        )
