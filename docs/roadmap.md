# Roadmap

## v0.1 — Foundation ✅

- Public repo, vision and architecture docs
- Python daemon skeleton: agent core interfaces, provider adapter
  interfaces, scheduler, channel interfaces
- `aboard` CLI skeleton (`init`, `run`, `chat`, `jobs`, `doctor`)
- TypeScript dashboard shell with widget layout
- `AGENT.md` / `SKILL.md` loading design

## v0.2 — First connectors ✅ (verification pending)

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

Remaining:

- Verification against a real Google account, then close #1–#7, #9

## v0.3 — Telegram channel (in progress)

Done:

- Channel core: owner pairing (deny-by-default, private chat only),
  message routing shared by future channels
- Telegram client: bring-your-own BotFather bot, long polling,
  inline keyboards ([setup guide](telegram-setup.md))
- Commands: `/today`, `/inbox`, `/briefing`, `/approvals`, `/help`
- Approvals over Telegram: push + inline Approve/Reject, same queue
  as the dashboard
- Daily briefing delivery to Telegram (opt-out available)

Remaining:

- Verification against a real bot, then close #10–#14
- Optional webhook mode for VPS deployments (#16)

## v0.4 — Agent loop

- Provider adapters (BYO API key) + agent loop with tool calling
- Free-text chat on Telegram, CLI, and dashboard; long-term memory
- Then: Discord channel, social connectors + stats widgets, WhatsApp
  via the official Cloud API

## Later

- More connectors and skills, mobile app
- **BizBoard** — a separate business-agent project: WhatsApp Business for
  customers, business dashboard, and full business trend reports, reusing
  the proven Aboard core.
