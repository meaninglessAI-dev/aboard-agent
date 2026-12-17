# Provider setup — bring your own AI API key

Aboard's agent loop (free-text chat on Telegram, CLI, and dashboard)
uses **your own** AI API key, or a local model. No shared key, no
lock-in: switch providers by changing two environment variables.

## Quick start

Pick a provider, set three variables, restart `aboard run` (or just
try `aboard chat`):

```bash
# Anthropic (Claude)
export ABOARD_PROVIDER=anthropic
export ABOARD_MODEL=claude-sonnet-4-5
export ANTHROPIC_API_KEY="..."

# OpenAI (ChatGPT)
export ABOARD_PROVIDER=openai
export ABOARD_MODEL=gpt-5
export OPENAI_API_KEY="..."

# Local model via Ollama — no key, nothing leaves your machine
export ABOARD_PROVIDER=ollama
export ABOARD_MODEL=llama3.1

aboard doctor   # shows provider/model, never the key
aboard chat "what's on tomorrow?"
```

## Providers

| `ABOARD_PROVIDER` | Key env var | Notes |
|---|---|---|
| `anthropic` | `ANTHROPIC_API_KEY` | Native Messages API adapter |
| `openai` | `OPENAI_API_KEY` | |
| `deepseek` | `DEEPSEEK_API_KEY` | |
| `qwen` | `DASHSCOPE_API_KEY` | Alibaba DashScope compatible mode |
| `openrouter` | `OPENROUTER_API_KEY` | Many models behind one key |
| `groq` | `GROQ_API_KEY` | |
| `ollama` | — (none) | Local; default `http://localhost:11434/v1` |
| `openai-compatible` | `ABOARD_API_KEY` | Any compatible endpoint; requires `ABOARD_BASE_URL` |

`ABOARD_MODEL` is always required — Aboard won't guess a model name
for you. `ABOARD_BASE_URL` overrides a provider's default endpoint
(useful for proxies, regional endpoints, or a remote Ollama).
`ABOARD_MAX_TOKENS` caps Anthropic replies (default 4096).

Google Gemini's native adapter is not built yet; until it lands,
Gemini models are reachable through OpenRouter or another
OpenAI-compatible gateway.

## Privacy — read this part

This is the honest trade-off of a bring-your-own-key agent:

- **Tool results go to your model provider.** When Aboard reads your
  calendar or an email thread to answer you, that content is sent to
  whichever provider you configured, under that provider's terms.
  Before the agent loop existed, email bodies never left your
  machine; now they can, *to your provider, at your direction*.
- **A local model avoids this entirely.** With Ollama, chat, calendar
  context, and email bodies all stay on your machine. Quality and
  tool-calling reliability vary by model — that's the trade.
- **History is minimal.** Conversation storage keeps your messages
  and Aboard's final replies (last 20 per channel). Tool results —
  email bodies especially — are used for the turn and never stored.
- **Writes stay approval-gated.** The model can *propose* sending an
  email or creating an event; it queues for your approval (dashboard,
  Telegram buttons, CLI) and cannot run it itself. Tool output is
  treated as data, not instructions, so a malicious email telling
  Aboard to forward your inbox still ends at your approval button.
- **Keys are env-only.** Never stored in the database, never logged,
  never shown by `aboard doctor`.

Retrieved long-term memory is part of that system prompt — see
[memory.md](memory.md) for exactly what is sent and the opt-out.

Telegram note: bot chats are not end-to-end encrypted, so chat
content also transits Telegram's servers (see
[telegram-setup.md](telegram-setup.md)).

## Cost caps

A runaway model can't spin forever on your bill: each turn is capped
at 8 model iterations and 12 tool calls, and tool results are
truncated to 8,000 characters before going back to the model.
Hitting a cap ends the turn with a plain "stopped after N" note.

## Troubleshooting

- **"I don't have an AI provider configured yet"** — `ABOARD_PROVIDER`
  is unset. Set it plus `ABOARD_MODEL` and the key, then restart.
- **`ABOARD_MODEL is not set`** — Aboard never guesses; name the model.
- **HTTP 401/403** — wrong or revoked key, or the key belongs to a
  different provider than `ABOARD_PROVIDER` says.
- **Model ignores tools / invents answers** — usually a small local
  model. Try a larger Ollama model or a hosted provider; Aboard's
  caps and approval gate still bound what it can do.
- **Slow Telegram replies** — normal for long turns; commands and
  approval buttons stay responsive while a turn runs.
