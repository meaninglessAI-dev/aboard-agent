"""Push notifications to the paired owner (v0.3, #13).

Best-effort by design: a failed Telegram send must never break the
approval queue, the scheduler, or a tool call. Everything here
swallows its own errors and reports success as a bool.
"""
from __future__ import annotations

from aboard.channels.core import Button, IdentityStore, OutboundMessage


def approval_message(approval: dict) -> OutboundMessage:
    return OutboundMessage(
        text=(f"🔐 Approval needed #{approval['id']}\n"
              f"{approval['description']}"),
        buttons=[[
            Button("✅ Approve", f"approve:{approval['id']}"),
            Button("🚫 Reject", f"reject:{approval['id']}"),
        ]],
    )


def notify_approval(approval: dict, client=None) -> bool:
    """Push a new pending approval to the paired Telegram owner."""
    try:
        from aboard.channels.telegram import TelegramClient, bot_token

        owner = IdentityStore().owner("telegram")
        if owner is None:
            return False
        if client is None:
            token = bot_token()
            if not token:
                return False
            client = TelegramClient(token)
        client.send_message(owner["chat_id"], approval_message(approval))
        return True
    except Exception:
        return False


def notify_owner(text: str, client=None) -> bool:
    """Push a plain message (e.g. the daily briefing) to the owner."""
    try:
        from aboard.channels.telegram import TelegramClient, bot_token

        owner = IdentityStore().owner("telegram")
        if owner is None:
            return False
        if client is None:
            token = bot_token()
            if not token:
                return False
            client = TelegramClient(token)
        client.send_message(owner["chat_id"], OutboundMessage(text))
        return True
    except Exception:
        return False


def briefing_push_enabled() -> bool:
    """Opt-out: ABOARD_TELEGRAM_BRIEFING=0 disables the 08:00 push.

    Telegram bot chats are not end-to-end encrypted, so briefing
    content transits Telegram's servers. The dashboard and /briefing
    command are unaffected.
    """
    import os

    return os.environ.get("ABOARD_TELEGRAM_BRIEFING", "1") != "0"


def deliver_briefing(briefing: dict, client=None) -> bool:
    """Push a generated briefing to the paired owner, if enabled."""
    if not briefing_push_enabled():
        return False
    text = f"🌅 {briefing['title']}\n\n{briefing['body']}"
    return notify_owner(text, client=client)
