"""FastAPI app for the Aboard daemon."""
from fastapi import FastAPI, Request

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


@app.get("/api/tools")
def tools() -> dict:
    """Agent tool registry (neutral JSON Schemas for provider adapters)."""
    from aboard.core.tools import tool_schemas

    return {"tools": tool_schemas()}


@app.post("/api/tools/{name}")
def call_tool_endpoint(name: str, arguments: dict | None = None) -> dict:
    """Call a tool. Approval-gated tools queue a pending approval."""
    from fastapi import HTTPException

    from aboard.core import ApprovalRequired
    from aboard.core.tools import ToolError, call_tool

    try:
        return {"result": call_tool(name, arguments or {})}
    except ApprovalRequired as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ToolError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/briefing/latest")
def briefing_latest() -> dict:
    """Latest generated briefing for the dashboard widget."""
    from aboard.core.briefing import BriefingStore

    briefing = BriefingStore().latest()
    return {"briefing": briefing, "status": "ok" if briefing else "none"}


@app.post("/api/briefing/generate")
def briefing_generate() -> dict:
    """Generate today's briefing now."""
    from aboard.core.briefing import generate_and_store

    return {"briefing": generate_and_store(), "status": "ok"}


@app.get("/api/approvals")
def approvals_list(status: str = "pending") -> dict:
    """Pending approvals for the dashboard widget."""
    from aboard.core.approvals import ApprovalStore

    return {"approvals": ApprovalStore().list(
        status=None if status == "all" else status)}


@app.post("/api/approvals/{approval_id}/approve")
def approvals_approve(approval_id: int) -> dict:
    from fastapi import HTTPException

    from aboard.core import approvals

    try:
        return {"approval": approvals.approve(approval_id)}
    except approvals.ApprovalError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/approvals/{approval_id}/reject")
def approvals_reject(approval_id: int) -> dict:
    from fastapi import HTTPException

    from aboard.core import approvals

    try:
        return {"approval": approvals.reject(approval_id)}
    except approvals.ApprovalError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/api/overview")
def overview() -> dict:
    """Dashboard overview payload (skeleton data until connectors land)."""
    return {
        "providers": list(KNOWN_PROVIDERS),
        "channels": CHANNELS,
        "jobs": [job.__dict__ for job in DEFAULT_JOBS],
        "widgets": ["calendar", "timetable", "tasks", "social-stats", "latest-updates"],
    }


@app.post("/api/chat")
def chat_turn(payload: dict) -> dict:
    """One dashboard chat turn through the agent loop (#21).

    Sync handler: FastAPI runs it in a threadpool, so a slow model
    turn never blocks the API. Writes stay approval-gated and surface
    in the Approvals widget.
    """
    from fastapi import HTTPException

    message = str(payload.get("message") or "").strip()
    if not message:
        raise HTTPException(status_code=422, detail="message is required")
    from aboard.core.agent import run_turn

    return {"reply": run_turn("dashboard", message)}


@app.get("/api/chat/history")
def chat_history() -> dict:
    from aboard.core.agent import ConversationStore

    return {"messages": [
        {"role": m.role, "content": m.content}
        for m in ConversationStore().history("dashboard")]}


@app.post("/api/chat/reset")
def chat_reset() -> dict:
    from aboard.core.agent import reset_conversation

    reset_conversation("dashboard")
    return {"status": "ok"}


@app.get("/api/memory")
def memory_list() -> dict:
    from aboard.core.memory import MemoryStore

    return {"facts": [
        {"text": f.text, "date": f.date} for f in MemoryStore().facts()]}


@app.post("/api/memory")
def memory_add(payload: dict) -> dict:
    from fastapi import HTTPException

    from aboard.core.memory import MemoryError, MemoryStore

    try:
        fact = MemoryStore().add(str(payload.get("text") or ""))
    except MemoryError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"fact": {"text": fact.text, "date": fact.date}}


@app.delete("/api/memory")
def memory_forget(payload: dict) -> dict:
    from fastapi import HTTPException

    from aboard.core.memory import MemoryError, MemoryStore

    try:
        fact = MemoryStore().forget(str(payload.get("selector") or ""))
    except MemoryError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"forgotten": {"text": fact.text, "date": fact.date}}


@app.post("/api/telegram/webhook")
def telegram_webhook(payload: dict, request: Request) -> dict:
    """Telegram webhook delivery (#16, optional VPS mode).

    Verifies X-Telegram-Bot-Api-Secret-Token against
    ABOARD_TELEGRAM_WEBHOOK_SECRET (constant-time), then routes the
    single update exactly like polling does. 404 when webhook mode
    is not configured, so polling deployments expose nothing.
    """
    import hmac

    from fastapi import HTTPException

    from aboard.channels.telegram import TelegramError, webhook_config

    try:
        config = webhook_config()
    except TelegramError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    if config is None:
        raise HTTPException(status_code=404, detail="webhook not configured")
    _, secret = config
    presented = request.headers.get("x-telegram-bot-api-secret-token", "")
    if not hmac.compare_digest(presented, secret):
        raise HTTPException(status_code=403, detail="bad secret token")
    from aboard.channels.router import build_router
    from aboard.channels.telegram import (
        TelegramClient, bot_token, process_updates,
    )

    token = bot_token()
    if not token:
        raise HTTPException(status_code=500,
                            detail="TELEGRAM_BOT_TOKEN not set")
    process_updates([payload], TelegramClient(token), build_router())
    return {"ok": True}
