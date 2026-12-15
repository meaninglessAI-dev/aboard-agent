"""Cron-style scheduler for always-on jobs."""
from dataclasses import dataclass


@dataclass
class Job:
    """A scheduled job. External actions stay approval-gated unless
    ``pre_approved`` is explicitly set by the owner for this job."""

    name: str
    schedule: str  # cron expression, e.g. "0 8 * * *" for daily 08:00
    task: str
    enabled: bool = True
    pre_approved: bool = False


DEFAULT_JOBS: list[Job] = [
    Job("daily-briefing", "0 8 * * *", "Prepare the morning briefing"),
    Job("calendar-sync", "*/15 * * * *", "Sync Google Calendar (read-only)"),
    Job("gmail-sync", "*/10 * * * *", "Sync Gmail metadata (read-only)"),
    Job("dashboard-refresh", "*/30 * * * *", "Refresh dashboard widgets and social stats"),
    Job("weekly-review", "0 18 * * 0", "Prepare the weekly review"),
]
