"""The `aboard` CLI: setup and administration for Aboard Agent."""
import typer

from aboard import __version__
from aboard.channels import CHANNELS
from aboard.providers import KNOWN_PROVIDERS
from aboard.scheduler import DEFAULT_JOBS

app = typer.Typer(help="Aboard Agent — get your life aboard.")
jobs_app = typer.Typer(help="Manage scheduled jobs.")
app.add_typer(jobs_app, name="jobs")
connectors_app = typer.Typer(help="Manage connectors (Google Calendar + Gmail, ...).")
app.add_typer(connectors_app, name="connectors")
tools_app = typer.Typer(help="Inspect and call agent tools.")
app.add_typer(tools_app, name="tools")
approvals_app = typer.Typer(help="Review approval-gated actions.")
app.add_typer(approvals_app, name="approvals")
channels_app = typer.Typer(help="Manage chat channels (Telegram, ...).")
app.add_typer(channels_app, name="channels")
memory_app = typer.Typer(help="Long-term memory: what Aboard remembers.")
app.add_typer(memory_app, name="memory")


@app.command()
def init() -> None:
    """First-time setup: choose an AI provider and store your API key."""
    typer.echo("Welcome aboard. Choose a provider: " + ", ".join(KNOWN_PROVIDERS))
    typer.echo("(Interactive setup lands in v0.1.x — see docs/roadmap.md)")


@app.command()
def run(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Start the always-on daemon: API + scheduler loop."""
    import threading

    import uvicorn

    from aboard.scheduler.runner import scheduler_loop

    typer.echo(f"Starting Aboard daemon on http://{host}:{port} "
               "(scheduler running, Ctrl+C to stop)")
    threading.Thread(target=scheduler_loop, daemon=True).start()
    from aboard.channels.telegram import bot_token, polling_loop
    from aboard.channels.router import build_router

    if bot_token():
        from aboard.channels.router import COMMAND_MENU
        from aboard.channels.telegram import TelegramClient, TelegramError

        client = TelegramClient(bot_token())
        try:
            client.set_my_commands(COMMAND_MENU)
        except TelegramError:
            pass  # menu registration is best-effort
        from aboard.channels.telegram import webhook_config

        try:
            webhook = webhook_config()
        except TelegramError as exc:
            typer.echo(f"Telegram: {exc}")
            webhook = None
        if webhook:
            url, secret = webhook
            try:
                client.set_webhook(url, secret)
                typer.echo(f"Telegram: webhook mode -> {url} "
                           "(polling off; they are mutually exclusive)")
            except TelegramError as exc:
                typer.echo(f"Telegram: setWebhook failed: {exc}")
        else:
            typer.echo("Telegram: long polling started")
            threading.Thread(
                target=polling_loop, args=(build_router(),),
                daemon=True).start()
    else:
        typer.echo("Telegram: TELEGRAM_BOT_TOKEN not set, channel off")
    uvicorn.run("aboard.main:app", host=host, port=port)


@app.command()
def chat(message: str = typer.Argument(None)) -> None:
    """Talk to your agent in the terminal.

    One-shot with an argument, or an interactive session without.
    /new starts a fresh conversation; exit/quit leaves.
    """
    from aboard.core.agent import reset_conversation, run_turn

    if message:
        typer.echo(run_turn("cli", message))
        return
    typer.echo("Aboard chat — /new for a fresh conversation, exit to leave.")
    while True:
        try:
            line = typer.prompt("you", prompt_suffix=" › ").strip()
        except (EOFError, KeyboardInterrupt):
            typer.echo()
            return
        if not line:
            continue
        if line.lower() in ("exit", "quit"):
            return
        if line == "/new":
            reset_conversation("cli")
            typer.echo("Fresh conversation started 🆕")
            continue
        typer.echo(run_turn("cli", line))


@jobs_app.command("list")
def jobs_list() -> None:
    """List scheduled jobs."""
    for job in DEFAULT_JOBS:
        state = "enabled" if job.enabled else "disabled"
        typer.echo(f"{job.name:20s} {job.schedule:15s} {state:8s} {job.task}")


@connectors_app.command("connect")
def connectors_connect(name: str, port: int = 8765,
                       write: bool = False) -> None:
    """Connect a connector, e.g. `aboard connectors connect google`."""
    if name != "google":
        typer.echo(f"Unknown connector: {name} (available: google)")
        raise typer.Exit(code=1)
    from aboard.connectors.google import flow, oauth

    try:
        flow.connect(port=port, write=write)
    except oauth.OAuthError as exc:
        typer.echo(f"Google connect failed: {exc}")
        if exc.hint:
            typer.echo(exc.hint)
        raise typer.Exit(code=1) from exc
    mode = "read + approval-gated writes" if write else "read-only"
    typer.echo(f"Google connected (Calendar + Gmail, {mode}). "
               "Tokens stored encrypted.")


@connectors_app.command("disconnect")
def connectors_disconnect(name: str) -> None:
    """Disconnect a connector and delete its stored tokens."""
    if name != "google":
        typer.echo(f"Unknown connector: {name} (available: google)")
        raise typer.Exit(code=1)
    from aboard.connectors.google.store import TokenStore

    removed = TokenStore().clear()
    typer.echo("Google disconnected." if removed else "Google was not connected.")


@connectors_app.command("sync")
def connectors_sync(name: str = typer.Argument("google-calendar")) -> None:
    """Sync a connector now, e.g. `aboard connectors sync google-calendar`."""
    from aboard.connectors.google import oauth

    try:
        if name in ("google-calendar", "google"):
            from aboard.connectors.google import calendar as google_calendar

            for calendar_id, count in google_calendar.sync_all().items():
                typer.echo(f"{calendar_id}: {count} events synced")
        elif name in ("gmail", "google-gmail"):
            from aboard.connectors.google import gmail

            count = gmail.sync_gmail()
            typer.echo(f"gmail: {count} messages synced (metadata only)")
        else:
            typer.echo(
                f"Unknown connector: {name} (available: google-calendar, gmail)"
            )
            raise typer.Exit(code=1)
    except oauth.OAuthError as exc:
        typer.echo(f"Sync failed: {exc}")
        if exc.hint:
            typer.echo(exc.hint)
        raise typer.Exit(code=1) from exc


@app.command()
def today() -> None:
    """Show today's synced calendar events, in local time."""
    from datetime import datetime

    from aboard.connectors.google import calendar as google_calendar

    tz = google_calendar.user_timezone()
    store = google_calendar.EventStore()
    status = google_calendar.calendar_status(store)
    if status == "not_connected":
        typer.echo("Google is not connected. Run `aboard connectors connect google`.")
        return
    if status == "never_synced":
        typer.echo("Connected, but never synced. Run "
                   "`aboard connectors sync google-calendar`.")
        return
    events = (google_calendar.demo_events_today(tz=tz) if status == "demo"
              else store.events_today(tz=tz))
    if not events:
        typer.echo("Nothing scheduled today 🎉")
        return
    for event in events:
        if event["all_day"]:
            when = "all day"
        else:
            when = datetime.fromisoformat(
                event["start_utc"]).astimezone(tz).strftime("%H:%M")
        typer.echo(f"{when}  {event['summary'] or '(no title)'}")


@app.command()
def inbox(limit: int = 10) -> None:
    """Show inbox highlights from synced Gmail metadata."""
    from aboard.connectors.google.gmail import MessageStore

    messages = MessageStore().highlights(limit=limit)
    if not messages:
        typer.echo("No inbox highlights (run `aboard connectors sync gmail`).")
        return
    for message in messages:
        marker = "*" if message["unread"] else " "
        typer.echo(
            f"{marker} {message['sender'] or '?'} — "
            f"{message['subject'] or '(no subject)'}"
        )


@connectors_app.command("status")
def connectors_status() -> None:
    """Show connector connection status."""
    from aboard.connectors.google.store import TokenStore

    state = "connected" if TokenStore().connected else "not connected"
    typer.echo(f"google: {state} (Calendar + Gmail, read-only)")


@app.command()
def doctor() -> None:
    """Check config, providers, connectors, and channels."""
    from aboard.connectors.google.store import TokenStore

    typer.echo(f"Aboard Agent {__version__}")
    from aboard.providers.base import ProviderError, resolve_provider

    try:
        provider = resolve_provider()
    except ProviderError as exc:
        typer.echo(f"Provider:  {exc}")
    else:
        typer.echo("Provider:  " + (
            provider.describe() if provider else
            "not configured (set ABOARD_PROVIDER + ABOARD_MODEL + key)"))
    typer.echo("Channels:  " + ", ".join(CHANNELS))
    typer.echo(f"Jobs:      {len(DEFAULT_JOBS)} default jobs")
    google = "connected" if TokenStore().connected else "not connected"
    typer.echo(f"Google:    {google} (run `aboard connectors connect google`)")
    from aboard.channels.core import IdentityStore
    from aboard.channels.telegram import TelegramClient, TelegramError, bot_token

    token = bot_token()
    if not token:
        typer.echo("Telegram:  TELEGRAM_BOT_TOKEN not set "
                   "(create a bot with @BotFather)")
    else:
        try:
            me = TelegramClient(token).get_me()
            paired = "owner paired" if IdentityStore().owner("telegram") \
                else "no owner paired yet (`aboard channels pair-code telegram`)"
            typer.echo(f"Telegram:  bot @{me.get('username')} reachable, {paired}")
        except TelegramError as exc:
            typer.echo(f"Telegram:  {exc}")


if __name__ == "__main__":
    app()


@tools_app.command("list")
def tools_list() -> None:
    """List agent tools and whether they need approval."""
    from aboard.core.tools import TOOLS

    for tool in TOOLS.values():
        gate = "approval" if tool.requires_approval else "read"
        typer.echo(f"{tool.name:22s} [{gate}] {tool.description}")


@tools_app.command("call")
def tools_call(name: str, arguments_json: str = typer.Argument("{}")) -> None:
    """Call an agent tool with JSON arguments, e.g.
    aboard tools call gmail.search '{"query": "invoice"}'"""
    import json

    from aboard.core import ApprovalRequired
    from aboard.core.tools import ToolError, call_tool

    try:
        arguments = json.loads(arguments_json)
    except json.JSONDecodeError as exc:
        typer.echo(f"Invalid JSON arguments: {exc}")
        raise typer.Exit(code=1) from exc
    try:
        result = call_tool(name, arguments)
    except (ToolError, ApprovalRequired) as exc:
        typer.echo(str(exc))
        raise typer.Exit(code=1) from exc
    typer.echo(json.dumps(result, indent=2, ensure_ascii=False, default=str))


@app.command()
def briefing() -> None:
    """Generate today's briefing now and print it."""
    from aboard.core.briefing import generate_and_store

    result = generate_and_store()
    typer.echo(result["title"])
    typer.echo(result["body"])


@jobs_app.command("run")
def jobs_run(name: str) -> None:
    """Run one scheduled job immediately."""
    from aboard.scheduler import DEFAULT_JOBS
    from aboard.scheduler.runner import run_job

    job = next((j for j in DEFAULT_JOBS if j.name == name), None)
    if job is None:
        typer.echo(f"Unknown job: {name} "
                   f"(available: {', '.join(j.name for j in DEFAULT_JOBS)})")
        raise typer.Exit(code=1)
    typer.echo(f"{name}: {run_job(job)}")


@jobs_app.command("run-due")
def jobs_run_due() -> None:
    """Run every job that is due right now (what the daemon loop does)."""
    from aboard.scheduler.runner import run_due

    results = run_due()
    if not results:
        typer.echo("No jobs due.")
    for name, result in results.items():
        typer.echo(f"{name}: {result}")


@approvals_app.command("list")
def approvals_list(all: bool = False) -> None:
    """List pending approvals (or all with --all)."""
    from aboard.core.approvals import ApprovalStore

    items = ApprovalStore().list(status=None if all else "pending")
    if not items:
        typer.echo("No pending approvals 🎉" if not all else "No approvals yet.")
        return
    for item in items:
        typer.echo(f"#{item['id']} [{item['status']}] {item['description']}")


@approvals_app.command("approve")
def approvals_approve(approval_id: int) -> None:
    """Approve and execute a pending action, exactly once."""
    from aboard.core import approvals

    try:
        item = approvals.approve(approval_id)
    except Exception as exc:
        typer.echo(f"Approval failed: {exc}")
        raise typer.Exit(code=1) from exc
    typer.echo(f"#{item['id']} approved and executed: {item['description']}")
    if item.get("result"):
        typer.echo(item["result"])


@approvals_app.command("reject")
def approvals_reject(approval_id: int) -> None:
    """Reject a pending action; it will never run."""
    from aboard.core import approvals

    try:
        item = approvals.reject(approval_id)
    except approvals.ApprovalError as exc:
        typer.echo(str(exc))
        raise typer.Exit(code=1) from exc
    typer.echo(f"#{item['id']} rejected: {item['description']}")


@channels_app.command("list")
def channels_list() -> None:
    """List channels and whether an owner is paired."""
    from aboard.channels.core import IdentityStore

    store = IdentityStore()
    for channel in CHANNELS:
        owner = store.owner(channel)
        if owner:
            who = owner.get("sender_name") or owner["sender_id"]
            typer.echo(f"{channel:10s} paired (owner: {who})")
        else:
            typer.echo(f"{channel:10s} not paired")


@channels_app.command("pair-code")
def channels_pair_code(channel: str) -> None:
    """Generate a one-time pairing code (valid 15 minutes)."""
    from aboard.channels.core import PAIRING_CODE_TTL_MINUTES, IdentityStore

    if channel not in CHANNELS or channel == "web":
        typer.echo(f"Unknown channel: {channel} "
                   f"(pairing applies to: telegram, discord, whatsapp)")
        raise typer.Exit(code=1)
    code = IdentityStore().create_pairing_code(channel)
    typer.echo(f"Pairing code for {channel} "
               f"(valid {PAIRING_CODE_TTL_MINUTES} minutes, single use):")
    typer.echo(f"  /start {code}")
    typer.echo("Send that to your bot in a private chat to become the owner.")


@channels_app.command("reset")
def channels_reset(channel: str) -> None:
    """Unpair the owner and invalidate any pairing code for a channel."""
    from aboard.channels.core import IdentityStore

    IdentityStore().reset(channel)
    typer.echo(f"{channel}: pairing reset. Generate a new code to re-pair.")


@memory_app.command("list")
def memory_list() -> None:
    """List remembered facts."""
    from aboard.core.memory import MemoryStore

    facts = MemoryStore().facts()
    if not facts:
        typer.echo("Nothing remembered yet. "
                   "Try `aboard memory add \"...\"` or say "
                   "\"remember that ...\" in chat.")
        return
    for index, fact in enumerate(facts, start=1):
        when = f"({fact.date}) " if fact.date else ""
        typer.echo(f"{index}. {when}{fact.text}")


@memory_app.command("add")
def memory_add(text: str) -> None:
    """Remember a fact."""
    from aboard.core.memory import MemoryError, MemoryStore

    try:
        fact = MemoryStore().add(text)
    except MemoryError as exc:
        typer.echo(str(exc))
        raise typer.Exit(code=1) from exc
    typer.echo(f"Remembered: {fact.text}")


@memory_app.command("forget")
def memory_forget(selector: str) -> None:
    """Forget a fact by number (from list) or matching text."""
    from aboard.core.memory import MemoryError, MemoryStore

    try:
        fact = MemoryStore().forget(selector)
    except MemoryError as exc:
        typer.echo(str(exc))
        raise typer.Exit(code=1) from exc
    typer.echo(f"Forgotten: {fact.text}")


@memory_app.command("path")
def memory_path_command() -> None:
    """Show the memory file path (edit it in any text editor)."""
    from aboard.core.memory import memory_path

    typer.echo(str(memory_path()))
