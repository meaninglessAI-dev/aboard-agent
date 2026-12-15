"""Gmail read sync, metadata only (v0.2, issue #4).

Full sync lists recent messages and stores metadata + snippets (never a
full mailbox mirror; bodies are fetched on demand later). Incremental
sync uses Gmail history IDs; an expired history ID (404) falls back to a
full resync.
"""
from __future__ import annotations

import base64
import json
import os
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from aboard.connectors.google.calendar import valid_access_token
from aboard.connectors.google.store import TokenStore, aboard_home

API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"
METADATA_HEADERS = ["Subject", "From", "Date"]


class GmailError(Exception):
    pass


class HistoryExpired(GmailError):
    pass


def _get_json(url: str, access_token: str) -> dict:
    request = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {access_token}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise HistoryExpired("History ID expired or not found") from exc
        body = exc.read().decode("utf-8", errors="replace")
        raise GmailError(f"Gmail API {exc.code}: {body[:300]}") from exc


def _headers(message: dict) -> dict[str, str]:
    headers = message.get("payload", {}).get("headers", [])
    return {h["name"].lower(): h["value"] for h in headers}


class MessageStore:
    """SQLite store for Gmail message metadata and sync state."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (aboard_home() / "aboard.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS gmail_messages (
                message_id TEXT PRIMARY KEY,
                thread_id TEXT,
                subject TEXT,
                sender TEXT,
                date_header TEXT,
                internal_date_ms INTEGER,
                snippet TEXT,
                label_ids TEXT,
                unread INTEGER NOT NULL DEFAULT 0,
                important INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS sync_state (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            """
        )
        self.conn.commit()

    def get_history_id(self) -> str | None:
        row = self.conn.execute(
            "SELECT value FROM sync_state WHERE key = 'gmail_history_id'"
        ).fetchone()
        return row["value"] if row else None

    def has_synced(self) -> bool:
        return self.get_history_id() is not None

    def set_history_id(self, history_id: str | None) -> None:
        if history_id:
            self.conn.execute(
                "INSERT OR REPLACE INTO sync_state (key, value) "
                "VALUES ('gmail_history_id', ?)",
                (str(history_id),),
            )
        else:
            self.conn.execute(
                "DELETE FROM sync_state WHERE key = 'gmail_history_id'"
            )
        self.conn.commit()

    def upsert_message(self, message: dict) -> None:
        headers = _headers(message)
        labels = message.get("labelIds", [])
        self.conn.execute(
            """
            INSERT OR REPLACE INTO gmail_messages
            (message_id, thread_id, subject, sender, date_header,
             internal_date_ms, snippet, label_ids, unread, important)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                message["id"], message.get("threadId"),
                headers.get("subject"), headers.get("from"),
                headers.get("date"),
                int(message.get("internalDate", 0)) or None,
                message.get("snippet"), json.dumps(labels),
                int("UNREAD" in labels), int("IMPORTANT" in labels),
            ),
        )
        self.conn.commit()

    def delete_message(self, message_id: str) -> None:
        self.conn.execute(
            "DELETE FROM gmail_messages WHERE message_id = ?", (message_id,)
        )
        self.conn.commit()

    def clear(self) -> None:
        self.conn.execute("DELETE FROM gmail_messages")
        self.conn.commit()

    def highlights(self, limit: int = 20) -> list[dict]:
        """Inbox highlights: important + unread first, then recency."""
        rows = self.conn.execute(
            """
            SELECT * FROM gmail_messages
            WHERE label_ids LIKE '%"INBOX"%'
            ORDER BY important DESC, unread DESC, internal_date_ms DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]

    def search_messages(self, query: str, limit: int = 20) -> list[dict]:
        like = f"%{query}%"
        rows = self.conn.execute(
            """
            SELECT * FROM gmail_messages
            WHERE subject LIKE ? OR sender LIKE ? OR snippet LIKE ?
            ORDER BY internal_date_ms DESC LIMIT ?
            """,
            (like, like, like, limit),
        ).fetchall()
        return [dict(row) for row in rows]

    def recent(self, limit: int = 20) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM gmail_messages ORDER BY internal_date_ms DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def _fetch_metadata(access_token: str, message_id: str) -> dict:
    params = [("format", "metadata")]
    params += [("metadataHeaders", h) for h in METADATA_HEADERS]
    query = urllib.parse.urlencode(params)
    return _get_json(f"{API_BASE}/messages/{message_id}?{query}", access_token)


def _full_sync(access_token: str, store: MessageStore, max_messages: int) -> int:
    profile = _get_json(f"{API_BASE}/profile", access_token)
    query = urllib.parse.urlencode({
        "q": "newer_than:30d in:inbox",
        "maxResults": str(max_messages),
    })
    listing = _get_json(f"{API_BASE}/messages?{query}", access_token)
    count = 0
    for ref in listing.get("messages", []):
        store.upsert_message(_fetch_metadata(access_token, ref["id"]))
        count += 1
    store.set_history_id(profile.get("historyId"))
    return count


def _incremental_sync(access_token: str, store: MessageStore) -> int:
    history_id = store.get_history_id()
    count = 0
    page_token = None
    latest_history_id = history_id
    while True:
        params = {"startHistoryId": history_id, "maxResults": "100"}
        if page_token:
            params["pageToken"] = page_token
        data = _get_json(
            f"{API_BASE}/history?{urllib.parse.urlencode(params)}", access_token
        )
        latest_history_id = data.get("historyId", latest_history_id)
        for record in data.get("history", []):
            for added in record.get("messagesAdded", []):
                message = added.get("message", {})
                if message.get("id"):
                    store.upsert_message(
                        _fetch_metadata(access_token, message["id"]))
                    count += 1
            for deleted in record.get("messagesDeleted", []):
                message = deleted.get("message", {})
                if message.get("id"):
                    store.delete_message(message["id"])
                    count += 1
            for changed in record.get("labelsAdded", []) + record.get("labelsRemoved", []):
                message = changed.get("message", {})
                if message.get("id"):
                    try:
                        store.upsert_message(
                            _fetch_metadata(access_token, message["id"]))
                        count += 1
                    except HistoryExpired:
                        store.delete_message(message["id"])
        page_token = data.get("nextPageToken")
        if not page_token:
            store.set_history_id(latest_history_id)
            return count


def sync_gmail(
    store: MessageStore | None = None, max_messages: int = 100,
) -> int:
    """Sync Gmail metadata; returns number of messages upserted/removed."""
    store = store or MessageStore()
    access_token = valid_access_token()
    if not store.get_history_id():
        return _full_sync(access_token, store, max_messages)
    try:
        return _incremental_sync(access_token, store)
    except HistoryExpired:
        store.clear()
        store.set_history_id(None)
        return _full_sync(access_token, store, max_messages)


def demo_messages(now_ms: int | None = None) -> list[dict]:
    """Sample inbox highlights for contributors without Google credentials."""
    now_ms = now_ms or int(time.time() * 1000)
    samples = [
        ("Demo: invoice due Friday", "Billing <billing@example.com>",
         "Your invoice is ready — payment due this Friday.", 1, 1, 35),
        ("Demo: flight confirmation", "Airline <no-reply@example.com>",
         "You are checked in. Boarding pass attached.", 1, 1, 180),
        ("Demo: weekly newsletter", "Digest <digest@example.com>",
         "This week in open source: agents, dashboards, and more.", 0, 0, 60 * 5),
        ("Demo: meeting notes", "Team <team@example.com>",
         "Notes and action items from today's sync.", 0, 0, 60 * 26),
    ]
    return [{
        "message_id": f"demo-{index}", "thread_id": f"demo-thread-{index}",
        "subject": subject, "sender": sender, "date_header": None,
        "internal_date_ms": now_ms - minutes * 60_000,
        "snippet": snippet,
        "label_ids": '["INBOX"' + (', "UNREAD"' if unread else "")
                     + (', "IMPORTANT"' if important else "") + "]",
        "unread": unread, "important": important,
    } for index, (subject, sender, snippet, unread, important, minutes)
        in enumerate(samples)]


def gmail_status(store: MessageStore | None = None) -> str:
    """One of: demo, not_connected, never_synced, ok."""
    if os.environ.get("ABOARD_DEMO_DATA") == "1":
        return "demo"
    tokens = TokenStore().load()
    if not tokens or not tokens.get("refresh_token"):
        return "not_connected"
    store = store or MessageStore()
    return "ok" if store.has_synced() else "never_synced"


def _extract_text(payload: dict) -> str:
    """Plain-text body from a Gmail payload, walking multipart parts."""
    mime = payload.get("mimeType", "")
    body = payload.get("body", {})
    data = body.get("data")
    if mime == "text/plain" and data:
        padded = data + "=" * (-len(data) % 4)
        return base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")
    texts = [_extract_text(part) for part in payload.get("parts", [])]
    return "\n".join(text for text in texts if text)


def read_thread(thread_id: str) -> dict:
    """Fetch a full thread on demand (bodies are never mirrored locally)."""
    if os.environ.get("ABOARD_DEMO_DATA") == "1":
        message = next(
            (m for m in demo_messages() if m["thread_id"] == thread_id), None)
        if message is None:
            raise GmailError(f"Demo thread not found: {thread_id}")
        return {"thread_id": thread_id, "messages": [{
            **message, "body": f"Demo body for: {message['subject']}",
        }]}
    access_token = valid_access_token()
    data = _get_json(
        f"{API_BASE}/threads/{urllib.parse.quote(thread_id)}?format=full",
        access_token,
    )
    messages = []
    for message in data.get("messages", []):
        headers = _headers(message)
        messages.append({
            "message_id": message["id"],
            "thread_id": message.get("threadId"),
            "subject": headers.get("subject"),
            "sender": headers.get("from"),
            "date_header": headers.get("date"),
            "snippet": message.get("snippet"),
            "body": _extract_text(message.get("payload", {}))[:20_000],
        })
    return {"thread_id": thread_id, "messages": messages}


def _post_json(url: str, access_token: str, payload: dict) -> dict:
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {access_token}",
                 "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise GmailError(f"Gmail API {exc.code}: {body[:300]}") from exc


def _raw_message(to: str, subject: str, body: str) -> str:
    from email.message import EmailMessage

    message = EmailMessage()
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    return base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")


def create_draft(to: str, subject: str, body: str) -> dict:
    """Create a Gmail draft. Approval-gated at the tool layer."""
    if os.environ.get("ABOARD_DEMO_DATA") == "1":
        return {"status": "demo", "draft_id": "demo-draft",
                "to": to, "subject": subject}
    created = _post_json(
        f"{API_BASE}/drafts", valid_access_token(),
        {"message": {"raw": _raw_message(to, subject, body)}})
    return {"status": "draft_created", "draft_id": created.get("id"),
            "to": to, "subject": subject}


def send_message(to: str, subject: str, body: str) -> dict:
    """Send an email. Approval-gated at the tool layer, always."""
    if os.environ.get("ABOARD_DEMO_DATA") == "1":
        return {"status": "demo", "message_id": "demo-sent",
                "to": to, "subject": subject}
    sent = _post_json(
        f"{API_BASE}/messages/send", valid_access_token(),
        {"raw": _raw_message(to, subject, body)})
    return {"status": "sent", "message_id": sent.get("id"),
            "thread_id": sent.get("threadId"), "to": to, "subject": subject}
