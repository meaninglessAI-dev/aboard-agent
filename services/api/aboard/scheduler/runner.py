"""Scheduler runner: executes due jobs (v0.2, issue #7).

Cron expressions are the usual five fields (minute hour day-of-month
month day-of-week) supporting `*`, `*/n`, lists, and ranges. Times are
the owner's local timezone. A daily job missed while the daemon was off
runs on startup the same day (catch-up), once.
"""
from __future__ import annotations

import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from aboard.connectors.google.store import aboard_home
from aboard.scheduler import DEFAULT_JOBS, Job


def _field_matches(field: str, value: int) -> bool:
    for part in field.split(","):
        if part == "*":
            return True
        if part.startswith("*/"):
            step = int(part[2:])
            if step > 0 and value % step == 0:
                return True
        elif "-" in part:
            low, high = part.split("-", 1)
            if int(low) <= value <= int(high):
                return True
        elif int(part) == value:
            return True
    return False


def cron_matches(expression: str, moment: datetime) -> bool:
    fields = expression.split()
    if len(fields) != 5:
        raise ValueError(f"Invalid cron expression: {expression!r}")
    minute, hour, dom, month, dow = fields
    # cron day-of-week: 0/7 = Sunday; Python weekday(): Monday = 0.
    cron_dow = (moment.weekday() + 1) % 7
    return (
        _field_matches(minute, moment.minute)
        and _field_matches(hour, moment.hour)
        and _field_matches(dom, moment.day)
        and _field_matches(month, moment.month)
        and (_field_matches(dow, cron_dow)
             or (cron_dow == 0 and _field_matches(dow, 7)))
    )


def _daily_time(expression: str) -> tuple[int, int] | None:
    """(hour, minute) if the expression is a fixed daily time, else None."""
    fields = expression.split()
    if len(fields) != 5:
        return None
    minute, hour, dom, month, dow = fields
    if dom == month == dow == "*" and minute.isdigit() and hour.isdigit():
        return int(hour), int(minute)
    return None


class JobState:
    """Last-run bookkeeping so each job fires once per scheduled slot."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (aboard_home() / "aboard.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS job_runs ("
            "job_name TEXT PRIMARY KEY, last_run_utc TEXT, last_result TEXT)"
        )
        self.conn.commit()

    def last_run(self, job_name: str) -> datetime | None:
        row = self.conn.execute(
            "SELECT last_run_utc FROM job_runs WHERE job_name = ?",
            (job_name,)).fetchone()
        return datetime.fromisoformat(row[0]) if row else None

    def record(self, job_name: str, when: datetime, result: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO job_runs VALUES (?, ?, ?)",
            (job_name, when.astimezone(timezone.utc).isoformat(), result[:500]),
        )
        self.conn.commit()


def _run_daily_briefing() -> str:
    from aboard.channels.notify import deliver_briefing
    from aboard.core.briefing import generate_and_store

    briefing = generate_and_store()
    delivered = deliver_briefing(briefing)  # best-effort, never raises
    suffix = ", delivered to Telegram" if delivered else ""
    return f"briefing #{briefing['id']} for {briefing['date']}{suffix}"


def _run_calendar_sync() -> str:
    from aboard.connectors.google import calendar as google_calendar

    if google_calendar.calendar_status() != "ok" and \
            google_calendar.calendar_status() != "never_synced":
        return "skipped: google not connected"
    results = google_calendar.sync_all()
    return f"synced {sum(results.values())} events"


def _run_gmail_sync() -> str:
    from aboard.connectors.google import gmail

    if gmail.gmail_status() not in ("ok", "never_synced"):
        return "skipped: google not connected"
    return f"synced {gmail.sync_gmail()} messages"


HANDLERS: dict[str, Callable[[], str]] = {
    "daily-briefing": _run_daily_briefing,
    "calendar-sync": _run_calendar_sync,
    "gmail-sync": _run_gmail_sync,
}


def run_job(job: Job, state: JobState | None = None,
            now: datetime | None = None) -> str:
    handler = HANDLERS.get(job.name)
    if handler is None:
        return f"skipped: no handler for {job.name} yet"
    result = handler()
    (state or JobState()).record(job.name, now or datetime.now(timezone.utc),
                                  result)
    return result


def due_jobs(jobs: list[Job], state: JobState, now_local: datetime) -> list[Job]:
    due = []
    for job in jobs:
        if not job.enabled or job.name not in HANDLERS:
            continue
        last = state.last_run(job.name)
        last_local = last.astimezone(now_local.tzinfo) if last else None
        if cron_matches(job.schedule, now_local):
            if last_local is None or last_local.replace(
                    second=0, microsecond=0) != now_local.replace(
                    second=0, microsecond=0):
                due.append(job)
            continue
        daily = _daily_time(job.schedule)
        if daily is not None:
            hour, minute = daily
            scheduled = now_local.replace(hour=hour, minute=minute,
                                          second=0, microsecond=0)
            if now_local >= scheduled and (
                    last_local is None or last_local.date() < now_local.date()):
                due.append(job)  # catch-up after downtime
    return due


def run_due(now: datetime | None = None,
            jobs: list[Job] | None = None,
            state: JobState | None = None) -> dict[str, str]:
    from aboard.connectors.google.calendar import user_timezone

    tz = user_timezone()
    now_local = (now or datetime.now(timezone.utc)).astimezone(tz)
    state = state or JobState()
    results = {}
    for job in due_jobs(jobs or DEFAULT_JOBS, state, now_local):
        try:
            results[job.name] = run_job(job, state=state, now=now_local)
        except Exception as exc:  # one bad job must not kill the daemon
            results[job.name] = f"error: {exc}"
            state.record(job.name, now_local, results[job.name])
    return results


def scheduler_loop(poll_seconds: int = 20) -> None:
    """Always-on loop used by `aboard run`."""
    while True:
        run_due()
        time.sleep(poll_seconds)
