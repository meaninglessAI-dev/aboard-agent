"""Daily briefing builder (v0.2, issue #7).

Builds a scannable morning briefing from the agent tools (calendar +
Gmail), stores it, and serves it to the dashboard's Latest updates
widget and the owner's channels. Deterministic template first; an LLM
polish pass can sit on top later via the provider adapters.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from aboard.connectors.google.store import aboard_home
from aboard.core.tools import call_tool


class BriefingStore:
    """SQLite store for generated briefings."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (aboard_home() / "aboard.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS briefings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_utc TEXT NOT NULL,
                date TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                payload TEXT NOT NULL
            )
            """
        )
        self.conn.commit()

    def save(self, briefing: dict) -> dict:
        cursor = self.conn.execute(
            "INSERT INTO briefings (created_utc, date, title, body, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            (briefing["created_utc"], briefing["date"], briefing["title"],
             briefing["body"], json.dumps(briefing)),
        )
        self.conn.commit()
        return {**briefing, "id": cursor.lastrowid}

    def latest(self) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM briefings ORDER BY id DESC LIMIT 1").fetchone()
        if row is None:
            return None
        payload = json.loads(row["payload"])
        payload["id"] = row["id"]
        return payload


def _sender_name(sender: str | None) -> str:
    if not sender:
        return "(unknown sender)"
    if "<" in sender:
        return sender.split("<")[0].strip().strip('"') or sender
    return sender


def build_briefing(now: datetime | None = None) -> dict:
    """Generate today's briefing from calendar + inbox tools."""
    from aboard.connectors.google.calendar import user_timezone

    tz = user_timezone()
    now_local = (now or datetime.now(timezone.utc)).astimezone(tz)
    today = call_tool("calendar.list_today", {"days": 1})
    inbox_status = None
    messages: list[dict] = []
    from aboard.connectors.google import gmail

    store = gmail.MessageStore()
    inbox_status = gmail.gmail_status(store)
    if inbox_status == "demo":
        messages = gmail.demo_messages()
    elif inbox_status == "ok":
        messages = store.highlights(limit=10)

    events = today["events"]
    timed = [e for e in events if not e["all_day"]]
    all_day = [e for e in events if e["all_day"]]
    unread = [m for m in messages if m["unread"]]
    important_unread = [m for m in unread if m["important"]]

    lines: list[str] = []
    lines.append("Today")
    if all_day:
        for event in all_day:
            lines.append(f"- all day · {event['summary'] or '(no title)'}")
    for event in timed:
        start = datetime.fromisoformat(event["start_utc"]).astimezone(tz)
        location = f" · {event['location']}" if event.get("location") else ""
        lines.append(
            f"- {start:%H:%M} · {event['summary'] or '(no title)'}{location}")
    if not events:
        hint = {
            "not_connected": "Google not connected yet — run "
                             "`aboard connectors connect google`.",
            "never_synced": "Calendar connected but never synced — run "
                            "`aboard connectors sync google-calendar`.",
        }.get(today["status"], "Nothing scheduled today 🎉")
        lines.append(f"- {hint}")

    lines.append("")
    lines.append("Needs attention")
    if important_unread:
        for message in important_unread:
            lines.append(
                f"- {_sender_name(message['sender'])}: "
                f"{message['subject'] or '(no subject)'}")
    elif unread:
        lines.append(f"- {len(unread)} unread, none flagged important.")
    elif inbox_status == "not_connected":
        lines.append("- Inbox not connected yet.")
    elif inbox_status == "never_synced":
        lines.append("- Inbox connected but never synced — run "
                     "`aboard connectors sync gmail`.")
    else:
        lines.append("- Inbox clear 🎉")

    lines.append("")
    lines.append("Good to know")
    lines.append(
        f"- {len(timed)} timed event(s), {len(all_day)} all-day, "
        f"{len(unread)} unread email(s).")

    return {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "date": now_local.date().isoformat(),
        "timezone": str(tz),
        "title": f"Morning briefing — {now_local:%A %d %B}",
        "body": "\n".join(lines),
        "calendar_status": today["status"],
        "inbox_status": inbox_status,
        "event_count": len(events),
        "unread_count": len(unread),
    }


def generate_and_store(store: BriefingStore | None = None) -> dict:
    """Build today's briefing and persist it as the latest."""
    return (store or BriefingStore()).save(build_briefing())
