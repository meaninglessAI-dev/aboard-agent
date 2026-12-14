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
    """Today's synced calendar events for the dashboard widgets."""
    from aboard.connectors.google.calendar import EventStore

    return {"events": EventStore().events_today()}


@app.get("/api/calendar/events")
def calendar_events(days: int = 7) -> dict:
    """Synced events for the next N days (default 7, max 30)."""
    from datetime import datetime, timedelta, timezone

    from aboard.connectors.google.calendar import EventStore

    days = max(1, min(days, 30))
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    events = EventStore().events_between(
        start.isoformat(), (start + timedelta(days=days)).isoformat()
    )
    return {"events": events, "days": days}


@app.get("/api/gmail/highlights")
def gmail_highlights(limit: int = 20) -> dict:
    """Inbox highlights for the dashboard widget."""
    from aboard.connectors.google.gmail import MessageStore

    return {"messages": MessageStore().highlights(limit=max(1, min(limit, 50)))}


@app.get("/api/overview")
def overview() -> dict:
    """Dashboard overview payload (skeleton data until connectors land)."""
    return {
        "providers": list(KNOWN_PROVIDERS),
        "channels": CHANNELS,
        "jobs": [job.__dict__ for job in DEFAULT_JOBS],
        "widgets": ["calendar", "timetable", "tasks", "social-stats", "latest-updates"],
    }
