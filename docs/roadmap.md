# Roadmap

## v0.1 — Foundation ✅

- Public repo, vision and architecture docs
- Python daemon skeleton: agent core interfaces, provider adapter
  interfaces, scheduler, channel interfaces
- `aboard` CLI skeleton (`init`, `run`, `chat`, `jobs`, `doctor`)
- TypeScript dashboard shell with widget layout
- `AGENT.md` / `SKILL.md` loading design

## v0.2 — First connectors (in progress)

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

- Verification against a real Google account, then close #1–#7
- Local chat + long-term memory

## v0.3 — Channels and social

- Telegram channel, then Discord
- Social connectors + stats widgets (views, likes, latest posts)
- Proactive reminders/briefings and the approval flow in every channel
- WhatsApp channel via the official Cloud API

## Later

- More connectors and skills, mobile app
- **BizBoard** — a separate business-agent project: WhatsApp Business for
  customers, business dashboard, and full business trend reports, reusing
  the proven Aboard core.
