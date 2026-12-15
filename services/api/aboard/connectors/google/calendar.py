"""Google Calendar read sync (v0.2, issue #2).

Polling sync via the scheduler: full sync for the next 30 days first,
then incremental sync with Google sync tokens. A 410 Gone response means
the sync token expired, so we fall back to a full resync.

Events are stored in SQLite (UTC), queried by the dashboard/API/CLI.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

from aboard.connectors.google import oauth
from aboard.connectors.google.flow import client_credentials
from aboard.connectors.google.store import TokenStore, aboard_home

API_BASE = "https://www.googleapis.com/calendar/v3"


def user_timezone() -> ZoneInfo | timezone:
    """Configured timezone (ABOARD_TIMEZONE, e.g. Asia/Shanghai).

    Defaults to the system local timezone. "Today" is always computed in
    this timezone, never in UTC.
    """
    name = os.environ.get("ABOARD_TIMEZONE")
    if name:
        return ZoneInfo(name)
    local = datetime.now().astimezone().tzinfo
    return local or timezone.utc


def _normalise_utc(value: str | None) -> str | None:
    """Normalise a Google dateTime (any offset) to a UTC ISO string.

    All-day dates (YYYY-MM-DD) are returned unchanged.
    """
    if not value or "T" not in value:
        return value
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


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
        start_utc = _normalise_utc(start.get("dateTime") or start.get("date"))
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
                    start_utc,
                    _normalise_utc(end.get("dateTime") or end.get("date")),
                    int(all_day), event.get("status"),
                    _normalise_utc(event.get("updated")),
                ),
            )
        self.conn.commit()

    def clear_calendar(self, calendar_id: str) -> None:
        self.conn.execute(
            "DELETE FROM calendar_events WHERE calendar_id = ?", (calendar_id,)
        )
        self.conn.commit()

    def events_between(
        self, start: datetime | str, end: datetime | str,
        tz: ZoneInfo | timezone | None = None,
    ) -> list[dict]:
        """Events starting in [start, end).

        Timed events are compared as UTC instants; all-day events are
        matched by their local date in `tz` (default: user timezone).
        """
        tz = tz or user_timezone()
        if isinstance(start, str):
            start = datetime.fromisoformat(start.replace("Z", "+00:00"))
        if isinstance(end, str):
            end = datetime.fromisoformat(end.replace("Z", "+00:00"))
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        start_date = start.astimezone(tz).date()
        end_date = end.astimezone(tz).date()
        rows = self.conn.execute(
            "SELECT * FROM calendar_events ORDER BY all_day DESC, start_utc"
        ).fetchall()
        result = []
        for row in rows:
            event = dict(row)
            if event["all_day"]:
                try:
                    event_date = date.fromisoformat(event["start_utc"])
                except ValueError:
                    continue
                if start_date <= event_date < end_date or (
                    end_date == start_date and event_date == start_date
                ):
                    result.append(event)
            else:
                start_dt = datetime.fromisoformat(event["start_utc"])
                if start <= start_dt < end:
                    result.append(event)
        return result

    def events_today(
        self, now: datetime | None = None,
        tz: ZoneInfo | timezone | None = None,
    ) -> list[dict]:
        """Today's events in the user's local timezone (not UTC)."""
        tz = tz or user_timezone()
        now_local = (now or datetime.now(timezone.utc)).astimezone(tz)
        start_local = datetime.combine(now_local.date(), time.min, tzinfo=tz)
        return self.events_between(
            start_local.astimezone(timezone.utc),
            (start_local + timedelta(days=1)).astimezone(timezone.utc),
            tz=tz,
        )

    def search_events(self, query: str, limit: int = 20) -> list[dict]:
        like = f"%{query}%"
        rows = self.conn.execute(
            """
            SELECT * FROM calendar_events
            WHERE summary LIKE ? OR description LIKE ? OR location LIKE ?
            ORDER BY start_utc LIMIT ?
            """,
            (like, like, like, limit),
        ).fetchall()
        return [dict(row) for row in rows]

    def has_synced(self) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM sync_state WHERE key LIKE 'calendar_sync_token:%' "
            "OR key = 'calendar_last_sync' LIMIT 1"
        ).fetchone()
        return row is not None

    def mark_synced(self) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO sync_state (key, value) "
            "VALUES ('calendar_last_sync', ?)",
            (datetime.now(timezone.utc).isoformat(),),
        )
        self.conn.commit()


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
            store.mark_synced()
            return count


def sync_all(store: EventStore | None = None) -> dict[str, int]:
    """Sync every selected calendar. Returns {calendar_id: event_count}."""
    store = store or EventStore()
    access_token = valid_access_token()
    results = {}
    for calendar in list_calendars(access_token):
        results[calendar["id"]] = sync_calendar(access_token, store, calendar["id"])
    return results


def demo_events_today(
    now: datetime | None = None, tz: ZoneInfo | timezone | None = None,
) -> list[dict]:
    """Sample events for today, for contributors without Google credentials.

    Enabled with ABOARD_DEMO_DATA=1 on the API, or NEXT_PUBLIC_ABOARD_DEMO=1
    on the web dashboard.
    """
    tz = tz or user_timezone()
    today = (now or datetime.now(timezone.utc)).astimezone(tz).date()
    samples = [
        ("Demo: team standup", 9, 0, 9, 30, "Video call"),
        ("Demo: focus block", 10, 0, 12, 0, None),
        ("Demo: lunch with a friend", 12, 30, 13, 30, "Cafe"),
        ("Demo: gym", 18, 0, 19, 0, None),
    ]
    events = [{
        "calendar_id": "demo", "event_id": "demo-all-day",
        "summary": "Demo: all-day reminder", "description": None,
        "location": None, "start_utc": today.isoformat(),
        "end_utc": (today + timedelta(days=1)).isoformat(),
        "all_day": 1, "status": "confirmed", "updated_utc": None,
    }]
    for index, (summary, sh, sm, eh, em, location) in enumerate(samples):
        start = datetime.combine(today, time(sh, sm), tzinfo=tz)
        end = datetime.combine(today, time(eh, em), tzinfo=tz)
        events.append({
            "calendar_id": "demo", "event_id": f"demo-{index}",
            "summary": summary, "description": None, "location": location,
            "start_utc": start.astimezone(timezone.utc).isoformat(),
            "end_utc": end.astimezone(timezone.utc).isoformat(),
            "all_day": 0, "status": "confirmed", "updated_utc": None,
        })
    return events


def calendar_status(store: EventStore | None = None) -> str:
    """One of: demo, not_connected, never_synced, ok."""
    if os.environ.get("ABOARD_DEMO_DATA") == "1":
        return "demo"
    tokens = TokenStore().load()
    if not tokens or not tokens.get("refresh_token"):
        return "not_connected"
    store = store or EventStore()
    return "ok" if store.has_synced() else "never_synced"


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
        raise CalendarError(f"Calendar API {exc.code}: {body[:300]}") from exc


def create_event(summary: str, start: str, end: str,
                 description: str | None = None,
                 location: str | None = None,
                 calendar_id: str = "primary") -> dict:
    """Create a calendar event. Approval-gated at the tool layer."""
    if os.environ.get("ABOARD_DEMO_DATA") == "1":
        return {"status": "demo", "event_id": "demo-created",
                "summary": summary, "start": start, "end": end}
    tz = user_timezone()
    payload: dict = {
        "summary": summary,
        "start": {"dateTime": start, "timeZone": str(tz)},
        "end": {"dateTime": end, "timeZone": str(tz)},
    }
    if description:
        payload["description"] = description
    if location:
        payload["location"] = location
    created = _post_json(
        f"{API_BASE}/calendars/{urllib.parse.quote(calendar_id)}/events",
        valid_access_token(), payload)
    return {"status": "created", "event_id": created.get("id"),
            "html_link": created.get("htmlLink"), "summary": summary,
            "start": start, "end": end}
