"""Neutral provider types and env config (v0.4, issue #18).

Adapters translate between these types and a provider's wire format.
Tool names are public/dotted here (`calendar.list_today`); adapters
translate to wire-safe names (`calendar_list_today`) because OpenAI and
Anthropic require function names matching ^[a-zA-Z0-9_-]{1,64}$.

Config is env-only, like everything else in Aboard: ABOARD_PROVIDER,
ABOARD_MODEL, ABOARD_BASE_URL, and the key from the provider's usual
env var. Keys are never stored or logged.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

WIRE_NAME = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


class ProviderError(Exception):
    pass


@dataclass
class ToolCall:
    id: str
    name: str  # public tool name, e.g. calendar.list_today
    arguments: dict = field(default_factory=dict)


@dataclass
class Message:
    role: str  # system | user | assistant | tool
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None  # for role="tool" results
    name: str | None = None  # public tool name for role="tool"


@dataclass
class Completion:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str | None = None
    usage: dict = field(default_factory=dict)


def wire_name(public_name: str) -> str:
    name = re.sub(r"[^a-zA-Z0-9_-]", "_", public_name)[:64]
    if not WIRE_NAME.match(name):
        raise ProviderError(f"Cannot make a wire-safe tool name from {public_name!r}")
    return name


class ToolNameMap:
    """Bidirectional public <-> wire tool-name translation, collision-checked."""

    def __init__(self, public_names):
        self.to_wire: dict[str, str] = {}
        self.to_public: dict[str, str] = {}
        for public in public_names:
            wire = wire_name(public)
            if wire in self.to_public and self.to_public[wire] != public:
                raise ProviderError(
                    f"Tool names {self.to_public[wire]!r} and {public!r} "
                    f"both map to wire name {wire!r}")
            self.to_wire[public] = wire
            self.to_public[wire] = public

    def public(self, wire: str) -> str:
        return self.to_public.get(wire, wire)


@dataclass
class ResolvedProvider:
    name: str
    model: str
    base_url: str
    api_key: str | None
    key_env: str
    key_required: bool = True

    @property
    def configured(self) -> bool:
        return bool(self.model) and (bool(self.api_key) or not self.key_required)

    def describe(self) -> str:
        """Doctor-safe description: never includes the key."""
        key = "key present" if self.api_key else (
            "no key needed" if not self.key_required
            else f"{self.key_env} not set")
        model = self.model or "ABOARD_MODEL not set"
        return f"{self.name} / {model} ({key})"


# name -> (default base_url, key env var, key required)
PRESETS: dict[str, tuple[str, str, bool]] = {
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY", True),
    "deepseek": ("https://api.deepseek.com/v1", "DEEPSEEK_API_KEY", True),
    "qwen": ("https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
             "DASHSCOPE_API_KEY", True),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", True),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", True),
    "ollama": ("http://localhost:11434/v1", "OLLAMA_API_KEY", False),
    "openai-compatible": ("", "ABOARD_API_KEY", True),
    "anthropic": ("https://api.anthropic.com/v1", "ANTHROPIC_API_KEY", True),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta",
               "GEMINI_API_KEY", True),
}

# Providers whose native adapter is not built yet (Anthropic #22, Gemini later).
NATIVE_LATER: set[str] = set()


def resolve_provider(env: dict | None = None) -> ResolvedProvider | None:
    """Resolve provider config from env. None = no provider configured."""
    env = os.environ if env is None else env
    name = (env.get("ABOARD_PROVIDER") or "").strip().lower()
    if not name:
        return None
    if name in NATIVE_LATER:
        raise ProviderError(
            f"Provider {name!r} needs its native adapter, which is not "
            "built yet. Use an OpenAI-compatible "
            "provider for now: " + ", ".join(sorted(PRESETS)))
    if name not in PRESETS:
        raise ProviderError(
            f"Unknown ABOARD_PROVIDER {name!r}. Known: "
            + ", ".join(sorted(PRESETS)))
    default_base, key_env, key_required = PRESETS[name]
    base_url = (env.get("ABOARD_BASE_URL") or default_base).rstrip("/")
    if not base_url:
        raise ProviderError(
            "ABOARD_BASE_URL is required for the generic "
            "openai-compatible provider")
    return ResolvedProvider(
        name=name,
        model=(env.get("ABOARD_MODEL") or "").strip(),
        base_url=base_url,
        api_key=env.get(key_env) or env.get("ABOARD_API_KEY") or None,
        key_env=key_env,
        key_required=key_required,
    )
