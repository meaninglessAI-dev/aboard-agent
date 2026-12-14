# Roadmap

## v0.1 — Foundation (current)

- Public repo, vision and architecture docs
- Python daemon skeleton: agent core interfaces, provider adapter
  interfaces, scheduler, channel interfaces
- `aboard` CLI skeleton (`init`, `run`, `chat`, `jobs`, `doctor`)
- TypeScript dashboard shell with widget layout
- `AGENT.md` / `SKILL.md` loading design

## v0.2 — First connectors

- Google Calendar + Gmail connectors
- Calendar/timetable widgets with real data
- Daily briefing scheduled job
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
