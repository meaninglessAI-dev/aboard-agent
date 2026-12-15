# Aboard Agent

**Get your life aboard.**

Aboard Agent is an open-source, always-on personal agent with a real dashboard — not just a chat box. It remembers, connects to your apps, acts with your approval, runs scheduled jobs by itself, and shows your day at a glance.

Bring your own AI API key and use the model you prefer: ChatGPT, Claude, Gemini, DeepSeek, Qwen, a local model, or any OpenAI-compatible provider. Your agent is not locked to one AI company, and your data stays under your control.

> Status: early development (v0.3 in progress). Google Calendar + Gmail connectors, live dashboard widgets, agent tools, daily briefing job, approval-gated writes, and the Telegram channel (commands, approval buttons, briefing push) work today — including a zero-setup demo mode. See [docs/roadmap.md](docs/roadmap.md).

## Why Aboard?

- **Dashboard-first** — calendar, timetable, tasks, social stats (post views, likes, latest updates), and agent activity in one view.
- **Any AI API** — native adapters for OpenAI, Anthropic, and Google Gemini, plus an OpenAI-compatible adapter covering OpenRouter, DeepSeek, Qwen, Groq, Ollama/local models, and more.
- **Always-on** — a built-in scheduler (cron-style jobs) runs your daily briefing, dashboard refreshes, reminders, and connector syncs by itself.
- **Talk to it anywhere** — its own web UI first, then Telegram, Discord, and WhatsApp (official Cloud API). One memory and one approval flow across every channel.
- **Extensible** — connectors, `SKILL.md` skills, and `AGENT.md` instructions/persona files.
- **Approval-gated** — sending messages, spending money, or deleting things needs your approval unless you explicitly pre-approve a job.
- **Self-hostable** — Python backend + TypeScript frontend, SQLite local-first, deploy with Docker Compose or systemd.

## Architecture at a glance

```text
apps/web          TypeScript / Next.js dashboard + chat UI
services/api      Python / FastAPI daemon: agent core, scheduler, channels, API
skills/           SKILL.md reusable skills
connectors/       Connector definitions (Calendar, Gmail, social, ...)
docs/             Architecture, roadmap, and design notes
```

The Python daemon is the always-on heart: agent loop, memory, provider adapters, scheduler, channel adapters, and the REST/WebSocket API the dashboard talks to. The `aboard` CLI shares the same core for setup and administration.

See [docs/architecture.md](docs/architecture.md) for the full design.

## Quick start

```bash
# Backend + CLI (Python 3.11+)
cd services/api
pip install -e .
aboard doctor

# Demo mode — no Google account needed
ABOARD_DEMO_DATA=1 aboard briefing
ABOARD_DEMO_DATA=1 aboard run        # API + scheduler on :8000

# Frontend (Node 20+)
cd apps/web
npm install
npm run dev                          # dashboard on :3000
```

To connect your real calendar and inbox, follow the
[Google setup guide](docs/google-setup.md) — bring your own Google
Cloud project, publish it to production **before** connecting (Testing
mode refresh tokens expire in 7 days), then:

```bash
export GOOGLE_CLIENT_ID="..." GOOGLE_CLIENT_SECRET="..."
export ABOARD_TIMEZONE="Asia/Shanghai"   # your timezone
aboard connectors connect google
aboard connectors sync google-calendar
aboard connectors sync gmail
aboard run
```

To talk to Aboard from Telegram, follow the
[Telegram setup guide](docs/telegram-setup.md) — create your own bot
with @BotFather, set `TELEGRAM_BOT_TOKEN`, pair yourself as owner,
and `aboard run` does the rest.

## Roadmap

- **v0.1** — repo, vision/architecture docs, local chat + memory + `AGENT.md`/`SKILL.md` loading, dashboard shell, provider adapter interfaces, scheduler + CLI skeleton.
- **v0.2** — Google Calendar + Gmail connectors, calendar/timetable/inbox/briefing widgets, agent tools, daily briefing job, approval-gated writes ✅ (real-account verification remaining).
- **v0.3** (in progress) — Telegram channel ✅ (commands, approval buttons, briefing push); Discord, social connectors + stats widgets, and WhatsApp after that.
- **v0.4** — agent loop + provider adapters: free-text chat on every channel.
- **Later** — more connectors, mobile, and BizBoard: a separate business-agent project (WhatsApp Business, business trend reports) built on the proven core.

## Contributing

Issues and pull requests are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first.

## Licence

Apache-2.0. See [LICENSE](LICENSE).
