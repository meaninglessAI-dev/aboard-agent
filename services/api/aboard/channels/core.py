"""Channel core: identity, owner pairing, message routing (v0.3, #10).

One agent core, many front doors. Telegram lands first; Discord and
WhatsApp reuse this layer later. Rules that hold on every channel:

- Deny by default: only the paired owner can command the agent.
- Pairing is explicit: the owner generates a one-time code locally
  (`aboard channels pair-code telegram`) and sends `/start <code>`.
  Codes are stored hashed, expire, and work exactly once.
- Private chats only: group messages are ignored entirely.
- Unpaired senders learn nothing about the owner's data or setup.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from aboard.connectors.google.store import aboard_home

PAIRING_CODE_TTL_MINUTES = 15


@dataclass(frozen=True)
class InboundMessage:
    channel: str            # "telegram", "discord", ...
    sender_id: str          # channel-native user id, as string
    chat_id: str            # channel-native chat id, as string
    text: str
    is_private: bool = True
    sender_name: str | None = None


@dataclass(frozen=True)
class Button:
    label: str
    callback_data: str      # short id only, e.g. "approve:3"


@dataclass
class OutboundMessage:
    text: str
    buttons: list[list[Button]] = field(default_factory=list)


@dataclass(frozen=True)
class CallbackEvent:
    channel: str
    sender_id: str
    chat_id: str
    data: str
    is_private: bool = True


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


class IdentityStore:
    """Owner pairings and one-time pairing codes, in SQLite."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (aboard_home() / "aboard.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS channel_owners (
                channel TEXT PRIMARY KEY,
                sender_id TEXT NOT NULL,
                chat_id TEXT NOT NULL,
                sender_name TEXT,
                paired_utc TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS pairing_codes (
                channel TEXT PRIMARY KEY,
                code_hash TEXT NOT NULL,
                expires_utc TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    # -- pairing codes -------------------------------------------------
    def create_pairing_code(self, channel: str) -> str:
        """Generate a one-time code; only its hash is stored."""
        code = secrets.token_urlsafe(9)
        expires = datetime.now(timezone.utc) + timedelta(
            minutes=PAIRING_CODE_TTL_MINUTES)
        self.conn.execute(
            "INSERT OR REPLACE INTO pairing_codes VALUES (?, ?, ?)",
            (channel, _hash_code(code), expires.isoformat()),
        )
        self.conn.commit()
        return code

    def redeem_pairing_code(self, channel: str, code: str,
                            sender_id: str, chat_id: str,
                            sender_name: str | None = None) -> bool:
        row = self.conn.execute(
            "SELECT * FROM pairing_codes WHERE channel = ?",
            (channel,)).fetchone()
        if row is None:
            return False
        expires = datetime.fromisoformat(row["expires_utc"])
        if datetime.now(timezone.utc) > expires:
            self.conn.execute(
                "DELETE FROM pairing_codes WHERE channel = ?", (channel,))
            self.conn.commit()
            return False
        if not hmac.compare_digest(row["code_hash"], _hash_code(code)):
            return False
        self.conn.execute(
            "DELETE FROM pairing_codes WHERE channel = ?", (channel,))
        self.conn.execute(
            "INSERT OR REPLACE INTO channel_owners VALUES (?, ?, ?, ?, ?)",
            (channel, sender_id, chat_id, sender_name,
             datetime.now(timezone.utc).isoformat()),
        )
        self.conn.commit()
        return True

    # -- owners ---------------------------------------------------------
    def owner(self, channel: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM channel_owners WHERE channel = ?",
            (channel,)).fetchone()
        return dict(row) if row else None

    def is_owner(self, channel: str, sender_id: str) -> bool:
        owner = self.owner(channel)
        return owner is not None and hmac.compare_digest(
            owner["sender_id"], str(sender_id))

    def reset(self, channel: str) -> None:
        self.conn.execute(
            "DELETE FROM channel_owners WHERE channel = ?", (channel,))
        self.conn.execute(
            "DELETE FROM pairing_codes WHERE channel = ?", (channel,))
        self.conn.commit()

    def list_owners(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM channel_owners ORDER BY channel").fetchall()
        return [dict(row) for row in rows]


CommandHandler = Callable[[InboundMessage, str], OutboundMessage | None]
CallbackHandler = Callable[[CallbackEvent], OutboundMessage | None]


class Router:
    """Routes inbound channel messages to command handlers.

    Handlers are registered per command name (without the slash).
    Free text goes to the optional text handler; until the agent loop
    lands (v0.4) that is a polite placeholder.
    """

    def __init__(self, identities: IdentityStore | None = None) -> None:
        self.identities = identities or IdentityStore()
        self.commands: dict[str, CommandHandler] = {}
        self.callbacks: dict[str, CallbackHandler] = {}
        self.text_handler: CommandHandler | None = None

    def command(self, name: str) -> Callable[[CommandHandler], CommandHandler]:
        def register(handler: CommandHandler) -> CommandHandler:
            self.commands[name] = handler
            return handler
        return register

    def callback(self, prefix: str) -> Callable[[CallbackHandler], CallbackHandler]:
        def register(handler: CallbackHandler) -> CallbackHandler:
            self.callbacks[prefix] = handler
            return handler
        return register

    def handle(self, message: InboundMessage) -> OutboundMessage | None:
        if not message.is_private:
            return None  # private chats only, silently
        text = message.text.strip()
        command, _, argument = text.partition(" ")
        command = command.lstrip("/").split("@")[0].lower()

        if command == "start" and argument.strip():
            return self._pair(message, argument.strip())

        if not self.identities.is_owner(message.channel, message.sender_id):
            # Deny by default, reveal nothing.
            if command == "start":
                return OutboundMessage(
                    "This bot is private. If you are the owner, generate a "
                    "pairing code with `aboard channels pair-code "
                    f"{message.channel}` and send `/start <code>`.")
            return None

        if text.startswith("/") and command in self.commands:
            return self.commands[command](message, argument.strip())
        if text.startswith("/"):
            return OutboundMessage(
                f"Unknown command /{command}. Try /help.")
        if self.text_handler is not None:
            return self.text_handler(message, text)
        return OutboundMessage(
            "Free-text chat arrives with the agent loop (v0.4). "
            "For now try /today, /inbox, /briefing or /approvals.")

    def is_free_text(self, message: InboundMessage) -> bool:
        """Owner free text that should run off the polling thread (#20)."""
        return (message.is_private
                and not message.text.strip().startswith("/")
                and self.text_handler is not None
                and self.identities.is_owner(message.channel,
                                             message.sender_id))

    def handle_callback(self, event: CallbackEvent) -> OutboundMessage | None:
        if not event.is_private:
            return None
        if not self.identities.is_owner(event.channel, event.sender_id):
            return None  # only the owner can decide, whoever taps
        prefix = event.data.split(":", 1)[0]
        handler = self.callbacks.get(prefix)
        return handler(event) if handler else None

    def _pair(self, message: InboundMessage, code: str) -> OutboundMessage:
        if self.identities.is_owner(message.channel, message.sender_id):
            return OutboundMessage("Already paired. Welcome back aboard ⚓")
        ok = self.identities.redeem_pairing_code(
            message.channel, code, message.sender_id, message.chat_id,
            message.sender_name)
        if ok:
            return OutboundMessage(
                "Paired ✅ You are now the owner on this channel. "
                "Try /today, /inbox, /briefing or /approvals.")
        return OutboundMessage(
            "That pairing code is invalid or expired. Generate a fresh "
            f"one with `aboard channels pair-code {message.channel}`.")
