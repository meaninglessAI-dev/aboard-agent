"""Telegram channel client (v0.3, #11).

Bring your own bot: create one with @BotFather and set
TELEGRAM_BOT_TOKEN. The token is a password — it is read from the
environment only and never logged or included in errors.

Transport is long polling (`getUpdates`): no public URL needed, which
suits self-hosting at home. Webhook mode is optional later work (#16);
the two are mutually exclusive on Telegram's side.

Stdlib HTTPS only, no new dependencies — same pattern as the Google
connectors.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

from aboard.channels.core import (
    CallbackEvent, InboundMessage, OutboundMessage, Router,
)
from aboard.connectors.google.store import aboard_home

API_BASE = "https://api.telegram.org"
MAX_MESSAGE_LENGTH = 4096
POLL_TIMEOUT_SECONDS = 30


class TelegramError(Exception):
    """Telegram API failure. Messages never contain the bot token."""


class TelegramConflict(TelegramError):
    """409: another poller is running, or a webhook is set."""


def bot_token() -> str | None:
    return os.environ.get("TELEGRAM_BOT_TOKEN") or None


def webhook_config() -> tuple[str, str] | None:
    """(url, secret) if webhook mode is configured, else None.

    Both ABOARD_TELEGRAM_WEBHOOK_URL (public HTTPS, ending in
    /api/telegram/webhook) and ABOARD_TELEGRAM_WEBHOOK_SECRET are
    required together; the secret is verified on every delivery.
    """
    url = os.environ.get("ABOARD_TELEGRAM_WEBHOOK_URL") or ""
    secret = os.environ.get("ABOARD_TELEGRAM_WEBHOOK_SECRET") or ""
    if url and secret:
        return url, secret
    if url or secret:
        raise TelegramError(
            "Webhook mode needs both ABOARD_TELEGRAM_WEBHOOK_URL and "
            "ABOARD_TELEGRAM_WEBHOOK_SECRET")
    return None


def split_message(text: str, limit: int = MAX_MESSAGE_LENGTH) -> list[str]:
    """Split long text into <=limit chunks, preferring line breaks."""
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    remaining = text
    while len(remaining) > limit:
        cut = remaining.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = limit
        chunks.append(remaining[:cut])
        remaining = remaining[cut:].lstrip("\n")
    if remaining:
        chunks.append(remaining)
    return chunks


class TelegramClient:
    def __init__(self, token: str,
                 transport: Callable[[str, dict], dict] | None = None) -> None:
        self._token = token
        self._transport = transport or self._https_transport

    def _https_transport(self, method: str, payload: dict) -> dict:
        url = f"{API_BASE}/bot{self._token}/{method}"
        request = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        try:
            with urllib.request.urlopen(
                    request, timeout=POLL_TIMEOUT_SECONDS + 15) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            try:
                return json.loads(body)
            except json.JSONDecodeError:
                raise TelegramError(
                    f"Telegram {method} failed: HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise TelegramError(
                f"Telegram {method} unreachable: {exc.reason}") from exc

    def call(self, method: str, payload: dict | None = None) -> object:
        response = self._transport(method, payload or {})
        if response.get("ok"):
            return response.get("result")
        code = response.get("error_code")
        description = response.get("description", "unknown error")
        if code == 409:
            raise TelegramConflict(
                "Telegram conflict (409): another Aboard instance is "
                "polling this bot, or a webhook is set. Stop the other "
                "poller, or delete the webhook, then restart. "
                f"({description})")
        if code == 429:
            retry_after = (response.get("parameters") or {}).get(
                "retry_after", 5)
            raise TelegramRateLimited(retry_after, description)
        raise TelegramError(f"Telegram {method} error {code}: {description}")

    # -- API surface ----------------------------------------------------
    def get_me(self) -> dict:
        return self.call("getMe")  # type: ignore[return-value]

    def get_updates(self, offset: int | None) -> list[dict]:
        payload: dict = {
            "timeout": POLL_TIMEOUT_SECONDS,
            "allowed_updates": ["message", "callback_query"],
        }
        if offset is not None:
            payload["offset"] = offset
        return self.call("getUpdates", payload)  # type: ignore[return-value]

    def send_message(self, chat_id: str, message: OutboundMessage) -> None:
        chunks = split_message(message.text)
        for index, chunk in enumerate(chunks):
            payload: dict = {"chat_id": chat_id, "text": chunk}
            # Buttons ride on the last chunk only.
            if message.buttons and index == len(chunks) - 1:
                payload["reply_markup"] = {"inline_keyboard": [
                    [{"text": button.label,
                      "callback_data": button.callback_data}
                     for button in row]
                    for row in message.buttons
                ]}
            self.call("sendMessage", payload)

    def send_chat_action(self, chat_id: str, action: str = "typing") -> None:
        self.call("sendChatAction", {"chat_id": chat_id, "action": action})

    def answer_callback(self, callback_id: str, text: str | None = None) -> None:
        payload: dict = {"callback_query_id": callback_id}
        if text:
            payload["text"] = text
        self.call("answerCallbackQuery", payload)

    def edit_message_text(self, chat_id: str, message_id: int,
                          text: str) -> None:
        self.call("editMessageText", {
            "chat_id": chat_id, "message_id": message_id,
            "text": split_message(text)[0],
        })

    def set_webhook(self, url: str, secret_token: str) -> None:
        self.call("setWebhook", {
            "url": url,
            "secret_token": secret_token,
            "allowed_updates": ["message", "callback_query"],
        })

    def delete_webhook(self) -> None:
        self.call("deleteWebhook", {})

    def get_webhook_info(self) -> dict:
        return self.call("getWebhookInfo")  # type: ignore[return-value]

    def set_my_commands(self, commands: list[tuple[str, str]]) -> None:
        self.call("setMyCommands", {"commands": [
            {"command": name, "description": description}
            for name, description in commands
        ]})


class TelegramRateLimited(TelegramError):
    def __init__(self, retry_after: float, description: str) -> None:
        super().__init__(
            f"Telegram rate limited; retry after {retry_after}s "
            f"({description})")
        self.retry_after = retry_after


class OffsetStore:
    """Persists the getUpdates offset so restarts don't reprocess."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (aboard_home() / "aboard.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS channel_offsets ("
            "channel TEXT PRIMARY KEY, offset_value INTEGER NOT NULL)")
        self.conn.commit()

    def get(self, channel: str = "telegram") -> int | None:
        row = self.conn.execute(
            "SELECT offset_value FROM channel_offsets WHERE channel = ?",
            (channel,)).fetchone()
        return row[0] if row else None

    def set(self, offset: int, channel: str = "telegram") -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO channel_offsets VALUES (?, ?)",
            (channel, offset))
        self.conn.commit()


def update_to_inbound(update: dict) -> InboundMessage | None:
    message = update.get("message")
    if not message or "text" not in message:
        return None
    sender = message.get("from") or {}
    chat = message.get("chat") or {}
    name = " ".join(part for part in
                    (sender.get("first_name"), sender.get("last_name"))
                    if part) or sender.get("username")
    return InboundMessage(
        channel="telegram",
        sender_id=str(sender.get("id", "")),
        chat_id=str(chat.get("id", "")),
        text=message["text"],
        is_private=chat.get("type") == "private",
        sender_name=name,
    )


def update_to_callback(update: dict) -> tuple[CallbackEvent, str, int | None] | None:
    """Returns (event, callback_query_id, message_id)."""
    query = update.get("callback_query")
    if not query:
        return None
    sender = query.get("from") or {}
    message = query.get("message") or {}
    chat = message.get("chat") or {}
    event = CallbackEvent(
        channel="telegram",
        sender_id=str(sender.get("id", "")),
        chat_id=str(chat.get("id", "")),
        data=query.get("data", ""),
        is_private=chat.get("type") == "private",
    )
    return event, str(query.get("id", "")), message.get("message_id")


def _run_free_text(inbound: InboundMessage, client: TelegramClient,
                   router: Router) -> None:
    """Agent turn off the polling thread, with a typing indicator (#20).

    A slow turn must never block commands or approval taps behind it.
    """
    stop = threading.Event()

    def typing() -> None:
        while not stop.is_set():
            try:
                client.send_chat_action(inbound.chat_id)
            except TelegramError:
                pass
            stop.wait(4)

    threading.Thread(target=typing, daemon=True).start()
    try:
        reply = router.text_handler(inbound, inbound.text.strip())  # type: ignore[misc]
    except Exception as exc:  # never die silently in a worker thread
        reply = OutboundMessage(f"⚠️ Something went wrong: {exc}")
    finally:
        stop.set()
    try:
        client.send_message(inbound.chat_id, reply)
    except TelegramError:
        pass


def process_updates(updates: list[dict], client: TelegramClient,
                    router: Router,
                    executor: Callable[[Callable[[], None]], None] | None = None
                    ) -> int | None:
    """Route one batch of updates; returns the next offset to persist.

    Owner free text runs via `executor` (a daemon thread by default) so
    agent turns don't block the polling loop; commands and callbacks
    stay synchronous. Tests inject an inline executor.
    """
    if executor is None:
        def executor(fn: Callable[[], None]) -> None:
            threading.Thread(target=fn, daemon=True).start()
    next_offset: int | None = None
    for update in updates:
        next_offset = update["update_id"] + 1
        inbound = update_to_inbound(update)
        if inbound is not None:
            if router.is_free_text(inbound):
                executor(lambda inbound=inbound:
                         _run_free_text(inbound, client, router))
                continue
            reply = router.handle(inbound)
            if reply is not None:
                client.send_message(inbound.chat_id, reply)
            continue
        callback = update_to_callback(update)
        if callback is not None:
            event, callback_id, message_id = callback
            reply = router.handle_callback(event)
            client.answer_callback(callback_id)
            if reply is not None and message_id is not None:
                client.edit_message_text(event.chat_id, message_id, reply.text)
    return next_offset


def polling_loop(router: Router, client: TelegramClient | None = None,
                 offsets: OffsetStore | None = None,
                 sleep: Callable[[float], None] = time.sleep) -> None:
    """Long-poll forever. Runs in a daemon thread inside `aboard run`."""
    token = bot_token()
    if client is None:
        if not token:
            return
        client = TelegramClient(token)
    try:
        client.delete_webhook()  # polling and webhook are exclusive
    except TelegramError:
        pass
    offsets = offsets or OffsetStore()
    offset = offsets.get()
    while True:
        try:
            updates = client.get_updates(offset)
        except TelegramRateLimited as exc:
            sleep(exc.retry_after)
            continue
        except TelegramConflict:
            # Another poller/webhook owns this bot; back off and retry so
            # fixing it doesn't require a restart.
            sleep(60)
            continue
        except TelegramError:
            sleep(5)
            continue
        if updates:
            next_offset = process_updates(updates, client, router)
            if next_offset is not None:
                offset = next_offset
                offsets.set(offset)
