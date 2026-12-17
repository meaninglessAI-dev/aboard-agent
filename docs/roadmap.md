# Roadmap

## v0.1 — Foundation ✅

- Public repo, vision and architecture docs
- Python daemon skeleton: agent core interfaces, provider adapter
  interfaces, scheduler, channel interfaces
- `aboard` CLI skeleton (`init`, `run`, `chat`, `jobs`, `doctor`)
- TypeScript dashboard shell with widget layout
- `AGENT.md` / `SKILL.md` loading design

## v0.2 — First connectors ✅

Done:

- Google OAuth with bring-your-own credentials, encrypted token storage
  ([setup guide](google-setup.md))
- Calendar read sync (incremental, timezone-correct) and Gmail metadata
  sync (history-incremental, bodies on demand only)
- Dashboard widgets with real data: calendar, timetable, inbox
  highlights, latest updates (briefing), plus demo mode
- Provider-agnostic agent tools: `calendar.list_today`,
  `calendar.search`, `gmail.search`, `gmail.read_thread`
- Scheduler runner (cron, local time, catch-up) and the daily briefing
  job; `aboard run` serves API + scheduler together
- Approval-gated writes (phase B): create event, draft, send — queued
  approvals, dashboard + CLI review, opt-in write scopes

Verified against a real Google account 2026-12-16; #1–#7, #9 closed.

## v0.3 — Telegram channel ✅

Done:

- Channel core: owner pairing (deny-by-default, private chat only),
  message routing shared by future channels
- Telegram client: bring-your-own BotFather bot, long polling,
  inline keyboards ([setup guide](telegram-setup.md))
- Commands: `/today`, `/inbox`, `/briefing`, `/approvals`, `/help`
- Approvals over Telegram: push + inline Approve/Reject, same queue
  as the dashboard
- Daily briefing delivery to Telegram (opt-out available)

Verified with a real bot 2026-12-16; #10–#14 closed.

Remaining:

- Optional webhook mode for VPS deployments (#16)

## v0.4 — Agent loop ✅

- Provider adapters (BYO API key): Anthropic native + OpenAI-compatible
  (OpenAI, DeepSeek, Qwen, OpenRouter, Groq, local Ollama)
  ([setup guide](provider-setup.md))
- Agent loop with tool calling, cost caps, approval-gated writes,
  untrusted-tool-output rule
- Free-text chat on Telegram (off-thread + typing), CLI, and dashboard
- Conversation history per channel (user + final reply only)

## v0.5 — Long-term memory ✅

- Human-readable `MEMORY.md` store + `aboard memory` CLI (#24)
- Remember/forget in chat, deterministic; `memory.remember` tool
  for owner-stated facts only (#25)
- Retrieval into the system prompt: keyword (Latin + CJK bigrams),
  relevant-then-recent within a budget, data-not-instructions (#26)
- Dashboard Memory card + API (#27)
- Memory guide + privacy note ([memory.md](memory.md)) (#28)

Later milestones: Gemini native adapter (#29, optional), Discord
channel, social connectors + stats widgets, WhatsApp via the official
Cloud API, optional Telegram webhook (#16).

## Later

- More connectors and skills, mobile app
- **BizBoard** — a separate business-agent project: WhatsApp Business for
  customers, business dashboard, and full business trend reports, reusing
  the proven Aboard core.
