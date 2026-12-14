"""AI provider adapters.

One interface, many AI APIs. Native adapters: OpenAI, Anthropic, Gemini.
OpenAI-compatible adapter: OpenRouter, DeepSeek, Qwen, Groq, Ollama/local.
"""
from dataclasses import dataclass, field


@dataclass
class Capabilities:
    """What a model can do, so the agent adapts instead of breaking."""

    tool_calling: bool = False
    vision: bool = False
    structured_output: bool = False
    context_tokens: int = 0


@dataclass
class ProviderConfig:
    name: str
    model: str
    api_key_env: str
    base_url: str | None = None
    capabilities: Capabilities = field(default_factory=Capabilities)


KNOWN_PROVIDERS: dict[str, ProviderConfig] = {
    "openai": ProviderConfig("openai", "gpt-5", "OPENAI_API_KEY",
                             capabilities=Capabilities(True, True, True, 400_000)),
    "anthropic": ProviderConfig("anthropic", "claude-sonnet-4-5", "ANTHROPIC_API_KEY",
                                capabilities=Capabilities(True, True, True, 200_000)),
    "gemini": ProviderConfig("gemini", "gemini-2.5-pro", "GEMINI_API_KEY",
                             capabilities=Capabilities(True, True, True, 1_000_000)),
    "openai-compatible": ProviderConfig(
        "openai-compatible", "", "ABOARD_API_KEY",
        capabilities=Capabilities(True, False, True, 128_000)),
}
