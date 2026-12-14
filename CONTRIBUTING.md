# Contributing to Aboard Agent

Thanks for your interest in Aboard Agent!

## Ground rules

- Be kind and constructive.
- Open an issue before large changes so we can align on direction.
- Keep the core provider-agnostic: no feature should hard-depend on a single AI provider.
- External actions (sending, spending, deleting) must stay approval-gated by default.
- Personal data stays local by default; connectors must document exactly what they read and send.

## Development

- Backend + CLI: Python 3.11+, FastAPI, Typer. Code lives in `services/api`.
- Frontend: TypeScript, Next.js. Code lives in `apps/web`.
- Skills are `SKILL.md` files under `skills/`; connectors are documented under `connectors/`.

## Pull requests

- Keep PRs focused; describe what changed and why.
- Update docs when behaviour or interfaces change.
- By contributing, you agree your contribution is licensed under Apache-2.0.
