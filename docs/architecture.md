# Architecture

Aboard Agent is an always-on personal agent. One Python daemon runs the agent
core, scheduler, channels, and API; a TypeScript dashboard and the `aboard`
CLI are clients of that core.

## Components

- **Agent core** (`services/api/aboard/core`) — planning loop, tool use,
  sub-agents, memory, and approval gates.
- **Provider adapters** (`services/api/aboard/providers`) — one interface,
  many AI APIs: OpenAI, Anthropic, and Gemini natively, plus an
  OpenAI-compatible adapter for OpenRouter, DeepSeek, Qwen, Groq,
  Ollama/local models, and similar. A capability matrix (tools, vision,
  structured output, context length) lets the agent adapt per model.
  Per-task model choice is user-configurable; API keys are bring-your-own
  and stored locally/encrypted.
- **Scheduler** (`services/api/aboard/scheduler`) — cron-style jobs:
  daily briefing, dashboard/social refresh, reminders, connector sync,
  weekly review. Jobs have run history and retries; external actions stay
  approval-gated unless a job is explicitly pre-approved.
- **Channels** (`services/api/aboard/channels`) — talk to the same agent
  from its web UI, Telegram, Discord, or WhatsApp (official Cloud API).
  Identity linking ensures only the owner can command the agent.
- **Connectors** (`connectors/`) — Calendar, Gmail, social platforms, and
  more. Each connector documents what it reads/sends and can contribute
  dashboard widgets.
- **Skills** (`skills/`) — reusable `SKILL.md` playbooks, optionally with
  Python scripts.
- **Dashboard** (`apps/web`) — TypeScript/Next.js widget dashboard:
  calendar, timetable, tasks, social stats, latest updates, agent activity
  and pending approvals.
- **CLI** (`aboard`) — `init`, `run`, `chat`, `config`, `connectors`,
  `skills`, `jobs`, `doctor`. Shares the backend core; no duplicated logic.

## Data and privacy

- SQLite local-first storage, Postgres-ready schema.
- Personal data stays on the user's machine/server by default.
- Connectors and providers only receive the data a task needs.
- Approvals are required before sending messages, spending money, or
  deleting data, unless the user pre-approves a specific job.

## Deployment

Docker Compose or systemd for the daemon; the dashboard is a static/SSR
Next.js app talking to the daemon over REST/WebSocket (OpenAPI contract).
