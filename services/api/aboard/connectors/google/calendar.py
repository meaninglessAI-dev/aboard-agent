"""Google Calendar read sync (v0.2, issue #2).

Polling sync via the scheduler: full sync for the next 30 days first,
then incremental sync with Google sync tokens. A 410 Gone response means
the sync token expired, so we fall back to a full resync.

Events are stored in SQLite (UTC), queried by the dashboard/API/CLI.
"""
from __future__ import annotations

import json
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from aboard.connectors.google import oauth
from aboard.connectors.google.flow import client_credentials
from aboard.connectors.google.store import TokenStore, aboard_home

API_BASE = "https://www.googleapis.com/calendar/v3"


class CalendarError(Exception):
    pass


class SyncTokenExpired(CalendarError):
    pass


def _get_json(url: str, access_token: str) -> dict:
    request = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {access_token}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 410:
            raise SyncTokenExpired("Sync token expired") from exc
        body = exc.read().decode("utf-8", errors="replace")
        raise CalendarError(f"Calendar API {exc.code}: {body[:300]}") from exc


def valid_access_token(store: TokenStore | None = None) -> str:
    """Return a usable access token, refreshing (and persisting) if needed."""
    store = store or TokenStore()
    tokens = store.load()
    if not tokens or not tokens.get("refresh_token"):
        raise oauth.OAuthError(
            "Google is not connected.",
            hint="Run `aboard connectors connect google` first.",
        )
    obtained_at = tokens.get("obtained_at", 0)
    expires_in = tokens.get("expires_in", 0)
    if tokens.get("access_token") and time.time() < obtained_at + expires_in - 60:
        return tokens["access_token"]
    client_id, client_secret = client_credentials()
    refreshed = oauth.refresh_access_token(
        client_id, client_secret, tokens["refresh_token"]
    )
    tokens.update(refreshed)
    tokens["obtained_at"] = int(time.time())
    store.save(tokens)
    return tokens["access_token"]


class EventStore:
    """SQLite store for synced calendar events and sync state."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (aboard_home() / "aboard.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS calendar_events (
                calendar_id TEXT NOT NULL,
                event_id TEXT NOT NULL,
                summary TEXT,
                description TEXT,
                location TEXT,
                start_utc TEXT NOT NULL,
                end_utc TEXT,
                all_day INTEGER NOT NULL DEFAULT 0,
                status TEXT,
                updated_utc TEXT,
                PRIMARY KEY (calendar_id, event_id)
            );
            CREATE TABLE IF NOT EXISTS sync_state (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            """
        )
        self.conn.commit()

    def get_sync_token(self, calendar_id: str) -> str | None:
        row = self.conn.execute(
            "SELECT value FROM sync_state WHERE key = ?",
            (f"calendar_sync_token:{calendar_id}",),
        ).fetchone()
        return row["value"] if row else None

    def set_sync_token(self, calendar_id: str, token: str | None) -> None:
        if token:
            self.conn.execute(
                "INSERT OR REPLACE INTO sync_state (key, value) VALUES (?, ?)",
                (f"calendar_sync_token:{calendar_id}", token),
            )
        else:
            self.conn.execute(
                "DELETE FROM sync_state WHERE key = ?",
                (f"calendar_sync_token:{calendar_id}",),
            )
        self.conn.commit()

    def upsert_event(self, calendar_id: str, event: dict) -> None:
        start = event.get("start", {})
        end = event.get("end", {})
        all_day = "date" in start
        start_utc = start.get("dateTime") or start.get("date")
        if not start_utc:
            return
        if event.get("status") == "cancelled":
            self.conn.execute(
                "DELETE FROM calendar_events WHERE calendar_id = ? AND event_id = ?",
                (calendar_id, event["id"]),
            )
        else:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO calendar_events
                (calendar_id, event_id, summary, description, location,
                 start_utc, end_utc, all_day, status, updated_utc)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    calendar_id, event["id"], event.get("summary"),
                    event.get("description"), event.get("location"),
                    start_utc, end.get("dateTime") or end.get("date"),
                    int(all_day), event.get("status"), event.get("updated"),
                ),
            )
        self.conn.commit()

    def clear_calendar(self, calendar_id: str) -> None:
        self.conn.execute(
            "DELETE FROM calendar_events WHERE calendar_id = ?", (calendar_id,)
        )
        self.conn.commit()

    def events_between(self, start_iso: str, end_iso: str) -> list[dict]:
        rows = self.conn.execute(
            """
            SELECT * FROM calendar_events
            WHERE start_utc >= ? AND start_utc < ?
            ORDER BY start_utc
            """,
            (start_iso, end_iso),
        ).fetchall()
        return [dict(row) for row in rows]

    def events_today(self, now: datetime | None = None) -> list[dict]:
        now = now or datetime.now(timezone.utc)
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return self.events_between(
            start.isoformat(), (start + timedelta(days=1)).isoformat()
        )


def list_calendars(access_token: str) -> list[dict]:
    data = _get_json(f"{API_BASE}/users/me/calendarList", access_token)
    return [
        cal for cal in data.get("items", [])
        if cal.get("selected", True) or cal.get("primary")
    ]


def _list_events_page(
    access_token: str, calendar_id: str, params: dict,
) -> dict:
    query = urllib.parse.urlencode(params)
    url = f"{API_BASE}/calendars/{urllib.parse.quote(calendar_id)}/events?{query}"
    return _get_json(url, access_token)


def sync_calendar(
    access_token: str, store: EventStore, calendar_id: str,
    days_ahead: int = 30,
) -> int:
    """Sync one calendar; returns number of events upserted/removed."""
    sync_token = store.get_sync_token(calendar_id)
    count = 0
    page_token = None
    while True:
        params: dict = {"singleEvents": "true", "maxResults": "250"}
        if sync_token:
            params["syncToken"] = sync_token
        else:
            now = datetime.now(timezone.utc)
            params["timeMin"] = now.isoformat()
            params["timeMax"] = (now + timedelta(days=days_ahead)).isoformat()
            params["orderBy"] = "startTime"
        if page_token:
            params["pageToken"] = page_token
        try:
            data = _list_events_page(access_token, calendar_id, params)
        except SyncTokenExpired:
            # Full resync: drop local copy and token, then start over.
            store.clear_calendar(calendar_id)
            store.set_sync_token(calendar_id, None)
            return sync_calendar(access_token, store, calendar_id, days_ahead)
        for event in data.get("items", []):
            store.upsert_event(calendar_id, event)
            count += 1
        page_token = data.get("nextPageToken")
        if not page_token:
            store.set_sync_token(calendar_id, data.get("nextSyncToken"))
            return count


def sync_all(store: EventStore | None = None) -> dict[str, int]:
    """Sync every selected calendar. Returns {calendar_id: event_count}."""
    store = store or EventStore()
    access_token = valid_access_token()
    results = {}
    for calendar in list_calendars(access_token):
        results[calendar["id"]] = sync_calendar(access_token, store, calendar["id"])
    return results
