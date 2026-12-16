"""Assemble the channel router with Aboard's commands (v0.3, #12).

Commands reuse the same agent tools and stores as the dashboard and
CLI — one core, many front doors. `/approvals` carries inline Approve/Reject buttons (#13).
"""
from __future__ import annotations

from datetime import datetime

from aboard.channels.core import (
    Button, CallbackEvent, InboundMessage, OutboundMessage, Router,
)

HELP_TEXT = (
    "⚓ Aboard Agent\n"
    "/today — today's calendar\n"
    "/inbox — inbox highlights\n"
    "/briefing — today's briefing\n"
    "/approvals — actions waiting for your approval\n"
    "/new — start a fresh conversation\n"
    "/help — this message\n"
    "Or just talk to me — free text works too."
)

COMMAND_MENU = [
    ("today", "Today's calendar"),
    ("inbox", "Inbox highlights"),
    ("briefing", "Today's briefing"),
    ("approvals", "Pending approvals"),
    ("new", "Start a fresh conversation"),
    ("help", "Show help"),
]

_STATUS_HINTS = {
    "not_connected": "Google not connected yet — run "
                     "`aboard connectors connect google`.",
    "never_synced": "Connected but never synced yet — run "
                    "`aboard connectors sync google-calendar` and "
                    "`aboard connectors sync gmail`.",
}


def _today_text() -> str:
    from aboard.connectors.google.calendar import user_timezone
    from aboard.core.tools import call_tool

    result = call_tool("calendar.list_today", {"days": 1})
    if result["status"] in _STATUS_HINTS:
        return "📅 Today\n" + _STATUS_HINTS[result["status"]]
    tz = user_timezone()
    from datetime import datetime as _dt
    lines = [f"📅 Today ({_dt.now(tz):%A %d %B})"]
    events = result["events"]
    for event in events:
        if event["all_day"]:
            lines.append(f"• all day · {event['summary'] or '(no title)'}")
    for event in events:
        if event["all_day"]:
            continue
        start = datetime.fromisoformat(event["start_utc"]).astimezone(tz)
        end = datetime.fromisoformat(event["end_utc"]).astimezone(tz)
        location = f" · {event['location']}" if event.get("location") else ""
        lines.append(
            f"• {start:%H:%M}–{end:%H:%M} · "
            f"{event['summary'] or '(no title)'}{location}")
    if not events:
        lines.append("Nothing scheduled today 🎉")
    return "\n".join(lines)


def _sender_name(sender: str | None) -> str:
    if not sender:
        return "(unknown sender)"
    if "<" in sender:
        return sender.split("<")[0].strip().strip('"') or sender
    return sender


def _inbox_text() -> str:
    from aboard.connectors.google import gmail

    store = gmail.MessageStore()
    status = gmail.gmail_status(store)
    if status in _STATUS_HINTS:
        return "📥 Inbox\n" + _STATUS_HINTS[status]
    messages = (gmail.demo_messages() if status == "demo"
                else store.highlights(limit=10))
    unread = sum(1 for m in messages if m["unread"])
    lines = [f"📥 Inbox highlights ({unread} unread)"]
    for message in messages[:10]:
        marker = "⭐ " if message["important"] else ""
        dot = "● " if message["unread"] else "○ "
        lines.append(
            f"{dot}{marker}{_sender_name(message['sender'])}: "
            f"{message['subject'] or '(no subject)'}")
    if not messages:
        lines.append("Inbox clear 🎉")
    return "\n".join(lines)


def _briefing_text() -> str:
    from aboard.core.briefing import generate_and_store

    briefing = generate_and_store()
    return f"🌅 {briefing['title']}\n\n{briefing['body']}"


def _approvals_message() -> OutboundMessage:
    from aboard.core.approvals import ApprovalStore

    pending = ApprovalStore().list()
    if not pending:
        return OutboundMessage("🔐 Approvals\nNothing waiting 🎉")
    lines = [f"🔐 Approvals ({len(pending)} pending)"]
    buttons = []
    for item in pending:
        lines.append(f"#{item['id']} {item['description']}")
        buttons.append([
            Button(f"✅ Approve #{item['id']}", f"approve:{item['id']}"),
            Button(f"🚫 Reject #{item['id']}", f"reject:{item['id']}"),
        ])
    return OutboundMessage("\n".join(lines), buttons=buttons)


def _decide(event: CallbackEvent, approve_it: bool) -> OutboundMessage:
    from aboard.core import approvals

    try:
        approval_id = int(event.data.split(":", 1)[1])
    except (IndexError, ValueError):
        return OutboundMessage("That button is no longer valid.")
    try:
        item = (approvals.approve(approval_id) if approve_it
                else approvals.reject(approval_id))
    except approvals.ApprovalError as exc:
        return OutboundMessage(f"⚠️ {exc}")
    except Exception as exc:  # execution failed; recorded in the queue
        return OutboundMessage(
            f"❌ #{approval_id} approved but execution failed: {exc}")
    verb = "✅ Approved and executed" if approve_it else "🚫 Rejected"
    return OutboundMessage(f"{verb}: {item['description']}")


def build_router() -> Router:
    router = Router()

    @router.command("help")
    def help_command(message: InboundMessage, argument: str) -> OutboundMessage:
        return OutboundMessage(HELP_TEXT)

    @router.command("start")
    def start_command(message: InboundMessage, argument: str) -> OutboundMessage:
        return OutboundMessage("Welcome aboard ⚓\n\n" + HELP_TEXT)

    @router.command("today")
    def today_command(message: InboundMessage, argument: str) -> OutboundMessage:
        return OutboundMessage(_today_text())

    @router.command("inbox")
    def inbox_command(message: InboundMessage, argument: str) -> OutboundMessage:
        return OutboundMessage(_inbox_text())

    @router.command("briefing")
    def briefing_command(message: InboundMessage,
                         argument: str) -> OutboundMessage:
        return OutboundMessage(_briefing_text())

    @router.command("approvals")
    def approvals_command(message: InboundMessage,
                          argument: str) -> OutboundMessage:
        return _approvals_message()

    @router.command("new")
    def new_command(message: InboundMessage, argument: str) -> OutboundMessage:
        from aboard.core.agent import reset_conversation

        reset_conversation(message.channel)
        return OutboundMessage("Fresh conversation started 🆕")

    def text_handler(message: InboundMessage, text: str) -> OutboundMessage:
        from aboard.core.agent import run_turn

        return OutboundMessage(run_turn(message.channel, text))

    router.text_handler = text_handler

    @router.callback("approve")
    def approve_callback(event: CallbackEvent) -> OutboundMessage:
        return _decide(event, approve_it=True)

    @router.callback("reject")
    def reject_callback(event: CallbackEvent) -> OutboundMessage:
        return _decide(event, approve_it=False)

    return router
