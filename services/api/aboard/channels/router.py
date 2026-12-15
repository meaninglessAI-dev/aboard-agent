"""Assemble the channel router with Aboard's commands.

Command handlers land in #12; approvals buttons in #13. For now the
router handles pairing plus /help, which already exercises the full
Telegram path end to end.
"""
from __future__ import annotations

from aboard.channels.core import InboundMessage, OutboundMessage, Router

HELP_TEXT = (
    "⚓ Aboard Agent\n"
    "/today — today's calendar\n"
    "/inbox — inbox highlights\n"
    "/briefing — today's briefing\n"
    "/approvals — actions waiting for your approval\n"
    "/help — this message"
)

COMMAND_MENU = [
    ("today", "Today's calendar"),
    ("inbox", "Inbox highlights"),
    ("briefing", "Today's briefing"),
    ("approvals", "Pending approvals"),
    ("help", "Show help"),
]


def build_router() -> Router:
    router = Router()

    @router.command("help")
    def help_command(message: InboundMessage, argument: str) -> OutboundMessage:
        return OutboundMessage(HELP_TEXT)

    @router.command("start")
    def start_command(message: InboundMessage, argument: str) -> OutboundMessage:
        return OutboundMessage("Welcome aboard ⚓\n\n" + HELP_TEXT)

    return router
