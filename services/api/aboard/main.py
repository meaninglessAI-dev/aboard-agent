"""FastAPI app for the Aboard daemon."""
from fastapi import FastAPI

from aboard import __version__
from aboard.channels import CHANNELS
from aboard.providers import KNOWN_PROVIDERS
from aboard.scheduler import DEFAULT_JOBS

app = FastAPI(title="Aboard Agent", version=__version__)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.get("/api/calendar/today")
def calendar_today() -> dict:
    """Today's events (user-local day) plus a status for empty states.

    status: demo | not_connected | never_synced | ok
    """
    from datetime import datetime

    from aboard.connectors.google import calendar as google_calendar

    tz = google_calendar.user_timezone()
    store = google_calendar.EventStore()
    status = google_calendar.calendar_status(store)
    if status == "demo":
        events = google_calendar.demo_events_today(tz=tz)
    elif status == "ok":
        events = store.events_today(tz=tz)
    else:
        events = []
    return {
        "events": events,
        "status": status,
        "timezone": str(tz),
        "date": datetime.now(tz).date().isoformat(),
    }


@app.get("/api/calendar/events")
def calendar_events(days: int = 7) -> dict:
    """Synced events for the next N days (default 7, max 30)."""
    from datetime import datetime, timedelta, timezone

    from aboard.connectors.google.calendar import EventStore

    from aboard.connectors.google import calendar as google_calendar

    days = max(1, min(days, 30))
    tz = google_calendar.user_timezone()
    now_local = datetime.now(tz)
    start_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    store = EventStore()
    status = google_calendar.calendar_status(store)
    if status == "demo":
        events = google_calendar.demo_events_today(tz=tz)
    elif status == "ok":
        events = store.events_between(
            start_local.astimezone(timezone.utc),
            (start_local + timedelta(days=days)).astimezone(timezone.utc),
            tz=tz,
        )
    else:
        events = []
    return {"events": events, "days": days, "status": status,
            "timezone": str(tz)}


@app.get("/api/gmail/highlights")
def gmail_highlights(limit: int = 20) -> dict:
    """Inbox highlights plus a status for empty states.

    status: demo | not_connected | never_synced | ok
    """
    from aboard.connectors.google import gmail

    limit = max(1, min(limit, 50))
    store = gmail.MessageStore()
    status = gmail.gmail_status(store)
    if status == "demo":
        messages = gmail.demo_messages()[:limit]
    elif status == "ok":
        messages = store.highlights(limit=limit)
    else:
        messages = []
    return {"messages": messages, "status": status}


@app.get("/api/overview")
def overview() -> dict:
    """Dashboard overview payload (skeleton data until connectors land)."""
    return {
        "providers": list(KNOWN_PROVIDERS),
        "channels": CHANNELS,
        "jobs": [job.__dict__ for job in DEFAULT_JOBS],
        "widgets": ["calendar", "timetable", "tasks", "social-stats", "latest-updates"],
    }
