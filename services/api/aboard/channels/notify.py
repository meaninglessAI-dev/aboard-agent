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
