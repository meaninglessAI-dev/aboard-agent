"""Provider-agnostic agent tools (v0.2, issue #6).

Each tool is a plain Python callable plus a JSON Schema describing its
arguments, so any AI API can use it: OpenAI/Anthropic/Gemini native tool
calling, or an OpenAI-compatible endpoint. `tool_schemas()` returns the
registry in a neutral shape; provider adapters translate from there.

Read tools run freely. Write tools (phase B, issue #9) must declare
`requires_approval=True` and are gated by the approval flow.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from aboard.core import ApprovalRequired


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict  # JSON Schema for the arguments object
    handler: Callable[..., Any]
    requires_approval: bool = False

    def schema(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
            "requires_approval": self.requires_approval,
        }


class ToolError(Exception):
    pass


def _calendar_list_today(days: int = 1) -> dict:
    from datetime import datetime, timedelta, timezone

    from aboard.connectors.google import calendar as google_calendar

    days = max(1, min(int(days), 30))
    tz = google_calendar.user_timezone()
    store = google_calendar.EventStore()
    status = google_calendar.calendar_status(store)
    if status == "demo":
        events = google_calendar.demo_events_today(tz=tz)
    elif status == "ok":
        start_local = datetime.now(tz).replace(
            hour=0, minute=0, second=0, microsecond=0)
        events = store.events_between(
            start_local.astimezone(timezone.utc),
            (start_local + timedelta(days=days)).astimezone(timezone.utc),
            tz=tz,
        )
    else:
        events = []
    return {"status": status, "timezone": str(tz), "events": events}


def _calendar_search(query: str, limit: int = 20) -> dict:
    from aboard.connectors.google import calendar as google_calendar

    store = google_calendar.EventStore()
    status = google_calendar.calendar_status(store)
    if status == "demo":
        needle = query.lower()
        events = [e for e in google_calendar.demo_events_today()
                  if needle in (e["summary"] or "").lower()]
    elif status == "ok":
        events = store.search_events(query, limit=max(1, min(int(limit), 50)))
    else:
        events = []
    return {"status": status, "events": events}


def _gmail_search(query: str, limit: int = 20) -> dict:
    from aboard.connectors.google import gmail

    store = gmail.MessageStore()
    status = gmail.gmail_status(store)
    if status == "demo":
        needle = query.lower()
        messages = [m for m in gmail.demo_messages()
                    if needle in (m["subject"] or "").lower()
                    or needle in (m["sender"] or "").lower()
                    or needle in (m["snippet"] or "").lower()]
    elif status == "ok":
        messages = store.search_messages(query, limit=max(1, min(int(limit), 50)))
    else:
        messages = []
    return {"status": status, "messages": messages}


def _gmail_read_thread(thread_id: str) -> dict:
    from aboard.connectors.google import gmail

    return gmail.read_thread(thread_id)


TOOLS: dict[str, Tool] = {
    tool.name: tool
    for tool in [
        Tool(
            name="calendar.list_today",
            description="List the owner's calendar events for today "
                        "(local timezone), optionally spanning more days.",
            parameters={
                "type": "object",
                "properties": {
                    "days": {"type": "integer", "minimum": 1, "maximum": 30,
                             "description": "Days to include from today (default 1)."},
                },
            },
            handler=_calendar_list_today,
        ),
        Tool(
            name="calendar.search",
            description="Search synced calendar events by title, "
                        "description, or location.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                },
                "required": ["query"],
            },
            handler=_calendar_search,
        ),
        Tool(
            name="gmail.search",
            description="Search synced inbox metadata (subject, sender, "
                        "snippet). Bodies are not stored; use "
                        "gmail.read_thread for full text.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                },
                "required": ["query"],
            },
            handler=_gmail_search,
        ),
        Tool(
            name="gmail.read_thread",
            description="Fetch one Gmail thread in full, including plain-"
                        "text bodies, on demand.",
            parameters={
                "type": "object",
                "properties": {"thread_id": {"type": "string"}},
                "required": ["thread_id"],
            },
            handler=_gmail_read_thread,
        ),
    ]
}


def tool_schemas() -> list[dict]:
    """Neutral tool schemas for provider adapters to translate."""
    return [tool.schema() for tool in TOOLS.values()]


def call_tool(name: str, arguments: dict | None = None,
              pre_approved: bool = False) -> Any:
    """Run a tool by name. Approval-gated tools refuse without approval."""
    tool = TOOLS.get(name)
    if tool is None:
        raise ToolError(
            f"Unknown tool: {name} (available: {', '.join(sorted(TOOLS))})")
    if tool.requires_approval and not pre_approved:
        raise ApprovalRequired(f"Approval required before: {name}")
    arguments = arguments or {}
    required = tool.parameters.get("required", [])
    missing = [key for key in required if key not in arguments]
    if missing:
        raise ToolError(f"{name} missing required argument(s): {missing}")
    allowed = set(tool.parameters.get("properties", {}))
    unknown = set(arguments) - allowed
    if unknown:
        raise ToolError(f"{name} got unknown argument(s): {sorted(unknown)}")
    return tool.handler(**arguments)
